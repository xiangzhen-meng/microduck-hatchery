"""Transport-independent errors and configuration validation."""
import math

class ApiError(Exception):

    def __init__(self, status, code, message, field_errors=None):
        super().__init__(message)
        self.status, self.code, self.message = (status, code, message)
        self.field_errors = field_errors or []

def validate_value(field, value):
    kind = field['type']
    if kind in ('integer', 'number'):
        ok = isinstance(value, (int, float)) and (not isinstance(value, bool)) and math.isfinite(value)
        if kind == 'integer':
            ok = ok and isinstance(value, int)
        if not ok:
            raise ApiError(422, 'invalid_value', '请输入有效数值', [{'path': field['path'], 'message': '数值类型不匹配'}])
        if field.get('minimum') is not None and value < field['minimum']:
            raise ApiError(422, 'out_of_range', '参数低于允许范围')
        if field.get('maximum') is not None and value > field['maximum']:
            raise ApiError(422, 'out_of_range', '参数超出允许范围')
    elif kind == 'string':
        if not isinstance(value, str) or len(value) > 200:
            raise ApiError(422, 'invalid_string', '名称或备注格式无效')
    if field.get('enum') and value not in field['enum']:
        raise ApiError(422, 'invalid_enum', '参数选项无效')
    return value
