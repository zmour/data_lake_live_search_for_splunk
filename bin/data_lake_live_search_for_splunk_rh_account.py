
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
                regex=r"""^[a-zA-Z][\w-]*$""", 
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
        'key_id',
        required=True,
        encrypted=False,
        default=None,
        validator=validator.Pattern(
            regex=r"""^[\w+/=.\-]{3,256}$""", 
        )
    ), 
    field.RestField(
        'secret_key',
        required=True,
        encrypted=True,
        default=None,
        validator=validator.String(
            max_len=256, 
            min_len=1, 
        )
    ), 
    field.RestField(
        'category',
        required=True,
        encrypted=False,
        default='1',
        validator=validator.Pattern(
            regex=r"""^(1|2|4)$""", 
        )
    ), 
    field.RestField(
        'region',
        required=False,
        encrypted=False,
        default='us-east-1',
        validator=validator.Pattern(
            regex=r"""^[a-z0-9-]{2,40}$""", 
        )
    ), 
    field.RestField(
        'endpoint',
        required=False,
        encrypted=False,
        default=None,
        validator=validator.Pattern(
            regex=r"""^$|^https?://[\w.\-:]+(/.*)?$""", 
        )
    )
]
model = RestModel(fields, name=None, special_fields=special_fields)


endpoint = SingleModel(
    'data_lake_live_search_for_splunk_account',
    model,
    config_name='account',
    need_reload=False,
)


if __name__ == '__main__':
    logging.getLogger().addHandler(logging.NullHandler())
    admin_external.handle(
        endpoint,
        handler=AdminExternalHandler,
    )
