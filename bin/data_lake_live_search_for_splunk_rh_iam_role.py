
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
        'arn',
        required=True,
        encrypted=False,
        default=None,
        validator=validator.Pattern(
            regex=r"""^arn:aws(-cn|-us-gov)?:iam::\d{12}:role/[\w+=,.@/-]+$""", 
        )
    ), 
    field.RestField(
        'external_id',
        required=False,
        encrypted=True,
        default=None,
        validator=validator.String(
            max_len=1224, 
            min_len=0, 
        )
    )
]
model = RestModel(fields, name=None, special_fields=special_fields)


endpoint = SingleModel(
    'data_lake_live_search_for_splunk_iam_role',
    model,
    config_name='iam_role',
    need_reload=False,
)


if __name__ == '__main__':
    logging.getLogger().addHandler(logging.NullHandler())
    admin_external.handle(
        endpoint,
        handler=AdminExternalHandler,
    )
