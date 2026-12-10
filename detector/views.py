import json
from django.conf import settings
from django.db import connection
from django.db.models import Count, Q
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST
from .models import Analysis, ActivityLog

def home(request):
    return render(request, "index.html")

def _log(request, action, details=None):
    ActivityLog.objects.create(
        action=action,
        details=details or {},
        ip_address=request.META.get("HTTP_X_FORWARDED_FOR", request.META.get("REMOTE_ADDR", "")).split(",")[0][:100],
        user_agent=request.META.get("HTTP_USER_AGENT", "")[:1000],
    )

def _row(item):
    return {
        "id": item.id, "filename": item.filename, "verdict": item.verdict,
        "ai_probability": item.ai_probability, "confidence": item.confidence,
        "width": item.width, "height": item.height, "file_size": item.file_size,
        "signals": item.signals, "method": item.method,
        "created_at": item.created_at.strftime("%Y-%m-%d %H:%M:%S"),
    }

@require_GET
def analyses_list(request):
    return JsonResponse([_row(x) for x in Analysis.objects.all()[:20]], safe=False)

@require_GET
def stats(request):
    result = Analysis.objects.aggregate(
        total=Count("id"), ai=Count("id", filter=Q(verdict="ai")),
        real=Count("id", filter=Q(verdict="real")),
        uncertain=Count("id", filter=Q(verdict="uncertain")),
    )
    return JsonResponse(result)

@csrf_exempt
@require_POST
def analyses_create(request):
    try:
        data = json.loads(request.body or b"{}")
        verdict = data.get("verdict")
        probability = data.get("aiProbability")
        if not data.get("filename") or verdict not in {"ai", "real", "uncertain"} or not isinstance(probability, int) or not 0 <= probability <= 100:
            return JsonResponse({"error": "Қате дерек жіберілді"}, status=400)
        method = data.get("method") if data.get("method") in {"neural", "heuristic"} else "heuristic"
        item = Analysis.objects.create(
            filename=str(data["filename"])[:200], verdict=verdict, ai_probability=probability,
            confidence=max(0, min(100, int(data.get("confidence") or 0))),
            width=max(0, int(data.get("width") or 0)), height=max(0, int(data.get("height") or 0)),
            file_size=max(0, int(data.get("fileSize") or 0)),
            signals=data.get("signals") if isinstance(data.get("signals"), list) else [], method=method,
        )
        _log(request, "image_analyzed", {"analysis_id": item.id, "filename": item.filename, "verdict": verdict, "ai_probability": probability})
        return JsonResponse({"id": item.id}, status=201)
    except (ValueError, TypeError, json.JSONDecodeError):
        return JsonResponse({"error": "Сұраныс өңделмеді"}, status=400)

def analyses_api(request):
    if request.method == "GET":
        return analyses_list(request)
    if request.method == "POST":
        return analyses_create(request)
    return JsonResponse({"error": "Әдіс қолдау таппайды"}, status=405)

@require_GET
def system(request):
    vendor = connection.vendor
    if vendor == "postgresql":
        db = connection.settings_dict
        host = db.get("HOST") or ""
        return JsonResponse({"database": "Neon PostgreSQL" if "neon.tech" in host else "PostgreSQL", "host": host, "region": __import__("os").environ.get("DATABASE_REGION", "Render/Neon панелінен көрсетіледі"), "storage": "Бұлттағы ортақ деректер қоры"})
    return JsonResponse({"database": "SQLite", "host": "local-file", "region": "Осы құрылғы", "storage": str(settings.DATA_DIR / "detector.sqlite")})

@csrf_exempt
@require_POST
def visit(request):
    _log(request, "site_visited")
    return JsonResponse({"ok": True}, status=201)
