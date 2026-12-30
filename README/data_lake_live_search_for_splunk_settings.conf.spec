[proxy]
proxy_enabled = <bool>
proxy_port = <integer>
proxy_url = <string>

[logging]
loglevel = <string>

[general]
delay = <integer> Delivery delay in minutes (default 5)
max_files = <integer>
max_events = <integer>
max_mb = <integer>
workers = <integer> Parallel downloads (1-32)
max_roots = <integer>
athena_workgroup = <string>
athena_output = <string>

[ai]
provider = auto|aitoolkit|openai|azure_openai|anthropic|bedrock|off
connection = <string> Splunk AI Toolkit connection name (empty = its default LLM)
endpoint = <string>
model = <string>
api_key = <string> Stored encrypted in storage/passwords
api_version = <string>
aws_account = <string>
region = <string>
mask = <bool>
max_context_kb = <integer>

[sources]
providers_off = <string>  source types hidden from Explore, comma-separated
hidden = <string>  provider:connection pairs hidden from Explore, comma-separated
