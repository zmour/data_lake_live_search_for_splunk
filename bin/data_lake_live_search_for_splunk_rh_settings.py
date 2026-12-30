
import import_declare_test

from splunktaucclib.rest_handler.endpoint import (
    field,
    validator,
    RestModel,
    MultipleModel,
)
from splunktaucclib.rest_handler import admin_external, util
from splunktaucclib.rest_handler.admin_external import AdminExternalHandler
import logging

util.remove_http_proxy_env_vars()


fields_proxy = [
    field.RestField(
        'proxy_enabled',
        required=False,
        encrypted=False,
        default=None,
        validator=None
    ), 
    field.RestField(
        'proxy_url',
        required=True,
        encrypted=False,
        default=None,
        validator=validator.AllOf(
            validator.String(
                max_len=4096, 
                min_len=1, 
            ), 
            validator.Pattern(
                regex=r"""^[a-zA-Z0-9][\w.-]*$""", 
            )
        )
    ), 
    field.RestField(
        'proxy_port',
        required=True,
        encrypted=False,
        default=None,
        validator=validator.Number(
            max_val=65535, 
            min_val=1, 
            is_int=True, 
        )
    )
]
model_proxy = RestModel(fields_proxy, name='proxy')


fields_logging = [
    field.RestField(
        'loglevel',
        required=True,
        encrypted=False,
        default='ERROR',
        validator=validator.Pattern(
            regex=r"""^DEBUG|INFO|WARNING|ERROR|CRITICAL$""", 
        )
    )
]
model_logging = RestModel(fields_logging, name='logging')


fields_general = [
    field.RestField(
        'delay',
        required=True,
        encrypted=False,
        default='5',
        validator=validator.Number(max_val=1440, min_val=0, is_int=True)
    ),
    field.RestField(
        'max_files',
        required=True,
        encrypted=False,
        default='100',
        validator=validator.Number(max_val=10000, min_val=1, is_int=True)
    ),
    field.RestField(
        'max_events',
        required=True,
        encrypted=False,
        default='10000',
        validator=validator.Number(max_val=1000000, min_val=1, is_int=True)
    ),
    field.RestField(
        'max_mb',
        required=True,
        encrypted=False,
        default='50',
        validator=validator.Number(max_val=2048, min_val=1, is_int=True)
    ),
    field.RestField(
        'workers',
        required=True,
        encrypted=False,
        default='8',
        validator=validator.Number(max_val=32, min_val=1, is_int=True)
    ),
    field.RestField(
        'max_roots',
        required=True,
        encrypted=False,
        default='25',
        validator=validator.Number(max_val=1000, min_val=1, is_int=True)
    ),
    field.RestField(
        'athena_workgroup',
        required=False,
        encrypted=False,
        default='primary',
        validator=validator.Pattern(regex=r"""^$|^[\w.-]{1,128}$""")
    ),
    field.RestField(
        'athena_output',
        required=False,
        encrypted=False,
        default=None,
        validator=validator.Pattern(regex=r"""^$|^s3://.+$""")
    )
]
model_general = RestModel(fields_general, name='general')


fields_ai = [
    field.RestField(
        'provider',
        required=True,
        encrypted=False,
        default='auto',
        validator=validator.Pattern(regex=r"""^(auto|aitoolkit|openai|azure_openai|anthropic|bedrock|off)$""")
    ),
    field.RestField(
        'connection',
        required=False,
        encrypted=False,
        default=None,
        validator=validator.String(max_len=256, min_len=0)
    ),
    field.RestField(
        'endpoint',
        required=False,
        encrypted=False,
        default=None,
        validator=validator.Pattern(regex=r"""^$|^https?://.+$""")
    ),
    field.RestField(
        'model',
        required=False,
        encrypted=False,
        default=None,
        validator=validator.String(max_len=256, min_len=0)
    ),
    field.RestField(
        'api_key',
        required=False,
        encrypted=True,
        default=None,
        validator=validator.String(max_len=4096, min_len=0)
    ),
    field.RestField(
        'api_version',
        required=False,
        encrypted=False,
        default='2024-06-01',
        validator=validator.String(max_len=32, min_len=0)
    ),
    field.RestField(
        'aws_account',
        required=False,
        encrypted=False,
        default=None,
        validator=validator.String(max_len=256, min_len=0)
    ),
    field.RestField(
        'region',
        required=False,
        encrypted=False,
        default='us-east-1',
        validator=validator.Pattern(regex=r"""^$|^[a-z0-9-]{2,40}$""")
    ),
    field.RestField(
        'mask',
        required=False,
        encrypted=False,
        default='1',
        validator=None
    ),
    field.RestField(
        'max_context_kb',
        required=False,
        encrypted=False,
        default='24',
        validator=validator.Number(max_val=512, min_val=1, is_int=True)
    )
]
model_ai = RestModel(fields_ai, name='ai')


endpoint = MultipleModel(
    'data_lake_live_search_for_splunk_settings',
    models=[
        model_proxy, 
        model_logging, 
        model_general, 
        model_ai
    ],
    need_reload=False,
)


if __name__ == '__main__':
    logging.getLogger().addHandler(logging.NullHandler())
    admin_external.handle(
        endpoint,
        handler=AdminExternalHandler,
    )
