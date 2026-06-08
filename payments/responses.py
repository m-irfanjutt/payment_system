from rest_framework import status as drf_status
from rest_framework.response import Response


def api_response(*, status_bool=True, status_code=drf_status.HTTP_200_OK, message='', data=None):
    return Response(
        {
            'status': status_bool,
            'status_code': status_code,
            'message': message,
            'data': data if data is not None else {},
        },
        status=status_code,
    )


def success(message='Success', data=None, status_code=drf_status.HTTP_200_OK):
    return api_response(status_bool=True, status_code=status_code, message=message, data=data)


def error(message='Error', data=None, status_code=drf_status.HTTP_400_BAD_REQUEST):
    return api_response(status_bool=False, status_code=status_code, message=message, data=data)
