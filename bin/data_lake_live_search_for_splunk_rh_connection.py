
import import_declare_test

from splunktaucclib.rest_handler.endpoint import (
    field,
    validator,
    RestModel,
    SingleModel,
)
from splunktaucclib.rest_handler import admin_external, util
from splunktaucclib.rest_handler.admin_external import AdminExternalHandler
import logging


util.remove_http_proxy_env_vars()


special_fields = [
    field.RestField(
        'name',
        required=True,
        encrypted=False,
        default=None,
        validator=validator.AllOf(
            validator.Pattern(
                regex=r"""^[A-Za-z0-9][\w.-]*$""", 
            ), 
            validator.String(
                max_len=64, 
                min_len=1, 
            )
        )
    )
]

fields = [
    field.RestField(
        'provider',
        required=True,
        encrypted=False,
        default=None,
        validator=validator.Pattern(regex=r"""^(aws|s3compat|azure|gcs|athena|bigquery|snowflake)$""")
    ),
    field.RestField(
        'auth_type',
        required=True,
        encrypted=False,
        default=None,
        validator=validator.Pattern(regex=r"""^[a-z_]{2,32}$""")
    ),
    field.RestField(
        'access_id',
        required=False,
        encrypted=False,
        default=None,
        validator=validator.String(max_len=1024, min_len=0)
    ),
    field.RestField(
        'key_id',
        required=False,
        encrypted=False,
        default=None,
        validator=validator.String(max_len=1024, min_len=0)
    ),
    field.RestField(
        'session_name',
        required=False,
        encrypted=False,
        default=None,
        validator=validator.String(max_len=1024, min_len=0)
    ),
    field.RestField(
        'role_arn',
        required=False,
        encrypted=False,
        default=None,
        validator=validator.String(max_len=1024, min_len=0)
    ),
    field.RestField(
        'external_id',
        required=False,
        encrypted=False,
        default=None,
        validator=validator.String(max_len=1024, min_len=0)
    ),
    field.RestField(
        'base',
        required=False,
        encrypted=False,
        default=None,
        validator=validator.String(max_len=1024, min_len=0)
    ),
    field.RestField(
        'token_file',
        required=False,
        encrypted=False,
        default=None,
        validator=validator.String(max_len=1024, min_len=0)
    ),
    field.RestField(
        'account_name',
        required=False,
        encrypted=False,
        default=None,
        validator=validator.String(max_len=1024, min_len=0)
    ),
    field.RestField(
        'tenant_id',
        required=False,
        encrypted=False,
        default=None,
        validator=validator.String(max_len=1024, min_len=0)
    ),
    field.RestField(
        'client_id',
        required=False,
        encrypted=False,
        default=None,
        validator=validator.String(max_len=1024, min_len=0)
    ),
    field.RestField(
        'workgroup',
        required=False,
        encrypted=False,
        default=None,
        validator=validator.String(max_len=1024, min_len=0)
    ),
    field.RestField(
        'output',
        required=False,
        encrypted=False,
        default=None,
        validator=validator.String(max_len=1024, min_len=0)
    ),
    field.RestField(
        'location',
        required=False,
        encrypted=False,
        default=None,
        validator=validator.String(max_len=1024, min_len=0)
    ),
    field.RestField(
        'connection',
        required=False,
        encrypted=False,
        default=None,
        validator=validator.String(max_len=1024, min_len=0)
    ),
    field.RestField(
        'account',
        required=False,
        encrypted=False,
        default=None,
        validator=validator.String(max_len=1024, min_len=0)
    ),
    field.RestField(
        'user',
        required=False,
        encrypted=False,
        default=None,
        validator=validator.String(max_len=1024, min_len=0)
    ),
    field.RestField(
        'region',
        required=False,
        encrypted=False,
        default=None,
        validator=validator.String(max_len=1024, min_len=0)
    ),
    field.RestField(
        'endpoint',
        required=False,
        encrypted=False,
        default=None,
        validator=validator.String(max_len=1024, min_len=0)
    ),
    field.RestField(
        'roots',
        required=False,
        encrypted=False,
        default=None,
        validator=validator.String(max_len=1024, min_len=0)
    ),
    field.RestField(
        'preset',
        required=False,
        encrypted=False,
        default=None,
        validator=validator.String(max_len=1024, min_len=0)
    ),
    field.RestField(
        'path_style',
        required=False,
        encrypted=False,
        default=None,
        validator=validator.String(max_len=1024, min_len=0)
    ),
    field.RestField(
        'cloud',
        required=False,
        encrypted=False,
        default=None,
        validator=validator.String(max_len=1024, min_len=0)
    ),
    field.RestField(
        'project',
        required=False,
        encrypted=False,
        default=None,
        validator=validator.String(max_len=1024, min_len=0)
    ),
    field.RestField(
        'warehouse',
        required=False,
        encrypted=False,
        default=None,
        validator=validator.String(max_len=1024, min_len=0)
    ),
    field.RestField(
        'role',
        required=False,
        encrypted=False,
        default=None,
        validator=validator.String(max_len=1024, min_len=0)
    ),
    field.RestField(
        'secret',
        required=False,
        encrypted=True,
        default=None,
        validator=validator.String(max_len=16384, min_len=0)
    ),
    field.RestField(
        'session_token',
        required=False,
        encrypted=True,
        default=None,
        validator=validator.String(max_len=16384, min_len=0)
    ),
    field.RestField(
        'account_key',
        required=False,
        encrypted=True,
        default=None,
        validator=validator.String(max_len=16384, min_len=0)
    ),
    field.RestField(
        'sas_token',
        required=False,
        encrypted=True,
        default=None,
        validator=validator.String(max_len=16384, min_len=0)
    ),
    field.RestField(
        'client_secret',
        required=False,
        encrypted=True,
        default=None,
        validator=validator.String(max_len=16384, min_len=0)
    ),
    field.RestField(
        'certificate',
        required=False,
        encrypted=True,
        default=None,
        validator=validator.String(max_len=16384, min_len=0)
    ),
    field.RestField(
        'connection_string',
        required=False,
        encrypted=True,
        default=None,
        validator=validator.String(max_len=16384, min_len=0)
    ),
    field.RestField(
        'service_account_json',
        required=False,
        encrypted=True,
        default=None,
        validator=validator.String(max_len=16384, min_len=0)
    ),
    field.RestField(
        'token',
        required=False,
        encrypted=True,
        default=None,
        validator=validator.String(max_len=16384, min_len=0)
    ),
    field.RestField(
        'private_key',
        required=False,
        encrypted=True,
        default=None,
        validator=validator.String(max_len=16384, min_len=0)
    ),
]
model = RestModel(fields, name=None, special_fields=special_fields)


endpoint = SingleModel(
    'data_lake_live_search_for_splunk_connection',
    model,
    config_name='connection',
    need_reload=False,
)


if __name__ == '__main__':
    logging.getLogger().addHandler(logging.NullHandler())
    admin_external.handle(
        endpoint,
        handler=AdminExternalHandler,
    )
