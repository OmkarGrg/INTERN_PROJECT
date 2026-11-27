
from django.http import JsonResponse


def api_home(request):
    return JsonResponse({
        "message": "HRMS People API is working!",
        "status": "success"
    })
