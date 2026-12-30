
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
                regex=r"""^[a-zA-Z][\w.-]*$""",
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
        'account_name',
        required=True,
        encrypted=False,
        default=None,
        validator=validator.Pattern(regex=r"""^[a-z0-9]{3,24}$""")
    ),
    field.RestField(
        'auth_type',
        required=True,
        encrypted=False,
        default='key',
        validator=validator.Pattern(regex=r"""^(key|sas|none)$""")
    ),
    field.RestField(
        'account_secret',
        required=False,
        encrypted=True,
        default=None,
        validator=validator.String(max_len=4096, min_len=0)
    ),
    field.RestField(
        'account_class_type',
        required=True,
        encrypted=False,
        default='1',
        validator=validator.Pattern(regex=r"""^(1|2|4)$""")
    )
]
model = RestModel(fields, name=None, special_fields=special_fields)


endpoint = SingleModel(
    'data_lake_live_search_for_splunk_azure',
    model,
    config_name='azure',
    need_reload=False,
)


if __name__ == '__main__':
    logging.getLogger().addHandler(logging.NullHandler())
    admin_external.handle(
        endpoint,
        handler=AdminExternalHandler,
    )
