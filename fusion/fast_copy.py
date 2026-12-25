from copy import deepcopy


def fast_copy(value):

    kind = type(value)

    if kind is dict:
        return {
            key: fast_copy(item)
            for key, item in value.items()
        }

    if kind is list:
        return [
            fast_copy(item)
            for item in value
        ]

    if (
        value is None
        or kind in (str, int, float, bool)
    ):
        return value

    return deepcopy(value)
