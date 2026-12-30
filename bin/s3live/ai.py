"""AI assistant backends.

provider = auto      the Splunk AI Toolkit's default LLM when the toolkit is installed, else the model below
           aitoolkit | ai command of the Splunk AI Toolkit (its connection, its default model)
           openai    any OpenAI-compatible endpoint (OpenAI, LM Studio, Ollama, vLLM, llama.cpp, Groq...)
           azure_openai, anthropic, bedrock (Converse API, signed with an AWS account of the Splunk Add-on for AWS)
           off"""
import json
import re

from . import creds, sigv4
from .aws import build_opener
from .net import HttpError, request

SYSTEM = ("You are a security and operations analyst inside Splunk. You receive log events read live from cloud "
          "storage (they are not indexed). Answer briefly and precisely, quote field values, and when useful propose "
          "SPL that starts with the given read command. Never invent events that are not in the context.")
MASKS = [(re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b"), "IP_x"), (re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "user@x"),
         (re.compile(r"\b\d{12}\b"), "ACCOUNT_x")]


def mask(text):
    for rx, rep in MASKS:
        text = rx.sub(rep, text)
    return text


def ai_settings(rest, app):
    s = {"provider": "auto", "endpoint": "", "model": "", "api_version": "2024-06-01", "region": "us-east-1",
         "aws_account": "", "mask": "1", "max_context_kb": "24", "api_key": None}
    for e in creds._entries(rest, (f"configs/conf-{app}_settings",), app):
        if e["name"] == "ai":
            for k, v in (e.get("content") or {}).items():
                if not k.startswith("eai:") and v not in (None, "", "******", "********"):
                    s[k] = v
    if s["provider"] not in ("auto", "aitoolkit", "off", "bedrock"):
        store = creds._secrets(rest, app)
        realm = f"__REST_CREDENTIAL__#{app}#configs/conf-{app}_settings"
        for c in store:
            if c.get("username") == "ai" and (c.get("realm") or "") in (realm, ""):
                try:
                    s["api_key"] = json.loads(c.get("clear_password") or "{}").get("api_key") or s["api_key"]
                except ValueError:
                    pass
    return s


def toolkit_installed(service):
    try:
        service.get("apps/local/Splunk_ML_Toolkit", output_mode="json")
        return True
    except Exception:
        return False


def ask_toolkit(service, prompt, model_hint=""):
    """Runs the ai command of the Splunk AI Toolkit with its default (or named) connection."""
    p = prompt.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    extra = f' connection="{model_hint}"' if model_hint else ""
    r = service.jobs.oneshot(f'| makeresults | ai prompt="{p}"{extra}', output_mode="json", count=0)
    j = json.loads(r.read())
    for m in j.get("messages", []):
        if m.get("type") in ("FATAL", "ERROR"):
            raise HttpError("AIToolkit", m.get("text", ""))
    for row in j.get("results", []):
        for k, v in row.items():
            if not k.startswith("_") and k not in ("prompt",) and v:
                return v if isinstance(v, str) else json.dumps(v)
    raise HttpError("AIToolkit", "the ai command returned no answer; check the default connection in the AI Toolkit")


def ask_model(s, prompt, opener, rest=None):
    prov, ep, model, key = s["provider"], (s.get("endpoint") or "").rstrip("/"), s.get("model"), s.get("api_key")
    if prov == "openai":
        ep = ep or "https://api.openai.com/v1"
        h = {"Authorization": f"Bearer {key}"} if key else {}
        j = json.loads(request(opener, "POST", ep + "/chat/completions", h,
                               {"model": model or "gpt-4o-mini", "temperature": 0.2,
                                "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]}, 120)[2])
        return j["choices"][0]["message"]["content"]
    if prov == "azure_openai":
        url = f"{ep}/openai/deployments/{model}/chat/completions?api-version={s.get('api_version') or '2024-06-01'}"
        j = json.loads(request(opener, "POST", url, {"api-key": key or ""},
                               {"temperature": 0.2, "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]}, 120)[2])
        return j["choices"][0]["message"]["content"]
    if prov == "anthropic":
        j = json.loads(request(opener, "POST", (ep or "https://api.anthropic.com") + "/v1/messages",
                               {"x-api-key": key or "", "anthropic-version": "2023-06-01"},
                               {"model": model or "claude-sonnet-4-5", "max_tokens": 1500, "system": SYSTEM,
                                "messages": [{"role": "user", "content": prompt}]}, 120)[2])
        return "".join(b.get("text", "") for b in j.get("content", []))
    if prov == "bedrock":
        acc = (s.get("aws_account") or "").partition(":")
        c = creds.client(rest, acc[0], acc[2] or None)
        region = s.get("region") or c.region
        from urllib.parse import quote
        url = f"https://bedrock-runtime.{region}.{c.suffix}/model/{quote(model or '', safe='')}/converse"
        body = json.dumps({"system": [{"text": SYSTEM}], "messages": [{"role": "user", "content": [{"text": prompt}]}],
                           "inferenceConfig": {"maxTokens": 1500, "temperature": 0.2}}).encode()
        h = sigv4.sign("POST", url, region, "bedrock", c.ak, c.sk, c.token, {"Content-Type": "application/json"}, payload=body)
        j = json.loads(request(c.opener, "POST", url, h, body, 120)[2])
        return "".join(b.get("text", "") for b in j["output"]["message"]["content"])
    raise HttpError("NoModel", "No AI model configured. Install the Splunk AI Toolkit or set a model in Settings › AI assistant.")


def build_prompt(question, context, read_spl, s):
    ctx = context or ""
    if str(s.get("mask", "1")) in ("1", "true"):
        ctx = mask(ctx)
    lim = int(s.get("max_context_kb") or 24) * 1024
    if len(ctx) > lim:
        ctx = ctx[:lim] + "\n[... truncated]"
    return (f"Read command used: {read_spl or '(none)'}\n\nEvents (one per line):\n{ctx}\n\nQuestion: {question}")


def answer(service, rest, app, question, context, read_spl, provider=None):
    s = ai_settings(rest, app)
    if provider:
        s["provider"] = provider
    if s["provider"] == "off":
        raise HttpError("Off", "The AI assistant is turned off in Settings › AI assistant.")
    prompt = build_prompt(question, context, read_spl, s)
    if s["provider"] in ("auto", "aitoolkit"):
        if toolkit_installed(service):
            return ask_toolkit(service, SYSTEM + "\n\n" + prompt, s.get("connection", "")), "Splunk AI Toolkit"
        if s["provider"] == "aitoolkit":
            raise HttpError("NoToolkit", "The Splunk AI Toolkit is not installed on this search head.")
        raise HttpError("NoModel", "No AI model: install the Splunk AI Toolkit and set its default LLM, "
                                   "or choose your own model in Settings › AI assistant.")
    from . import sources
    opener = build_opener(sources._proxy(rest, app, (f"{app}_settings",)))
    return ask_model(s, prompt, opener, rest), f"{s['provider']} · {s.get('model') or 'default'}"
