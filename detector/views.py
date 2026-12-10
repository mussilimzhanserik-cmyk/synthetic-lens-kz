import json
import os
import gc
import logging
import urllib.request
from functools import lru_cache
from pathlib import Path
import numpy as np
import onnxruntime as ort
from PIL import Image, UnidentifiedImageError
from django.conf import settings
from django.db import connection
from django.db.models import Count, Q
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST
from .models import Analysis, ActivityLog

logger = logging.getLogger(__name__)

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

@csrf_exempt
@require_POST
def detectra(request):
    """Run the ONNX detector on the Django server; never store the uploaded image."""
    upload = request.FILES.get("image")
    if not upload or upload.size > 10 * 1024 * 1024:
        return JsonResponse({"error": "Сурет жоқ немесе көлемі 10 МБ-тан асады"}, status=400)
    try:
        image = Image.open(upload).convert("RGB")
        width, height = image.size
        scale = 440 / min(width, height)
        resized = image.resize((round(width * scale), round(height * scale)), Image.Resampling.BILINEAR)
        left, top = (resized.width - 384) // 2, (resized.height - 384) // 2
        crop = np.asarray(resized.crop((left, top, left + 384, top + 384)), dtype=np.float32) / 255.0
        mean = np.array([.485, .456, .406], dtype=np.float32)
        std = np.array([.229, .224, .225], dtype=np.float32)
        tensor = ((crop - mean) / std).transpose(2, 0, 1)[None, ...].astype(np.float32)
        del image, resized, crop, mean, std
        gc.collect()
        session = _detectra_session()
        output = session.run(None, {session.get_inputs()[0].name: tensor})
        logit = float(output[0].reshape(-1)[0])
        del output, tensor
        gc.collect()
        probability = 1 / (1 + np.exp(-np.clip(logit, -80, 80)))
        score = round(float(probability) * 100)
        verdict = "ai" if probability >= .65 else "real" if probability <= .35 else "uncertain"
        return JsonResponse({
            "filename": upload.name[:200], "verdict": verdict, "aiProbability": score,
            "confidence": round(max(float(probability), 1 - float(probability)) * 100),
            "signals": [{"name": "Detectra нейрондық моделі (Django сервері)", "value": f"AI ықтималдығы {score}%", "raw": score}],
            "width": width, "height": height, "fileSize": upload.size,
            "method": "neural", "modelName": "Detectra v3 / ONNX (Django сервері)",
        })
    except (UnidentifiedImageError, OSError, ValueError):
        return JsonResponse({"error": "Суретті оқу мүмкін болмады"}, status=400)
    except Exception:
        logger.exception("Detectra inference failed")
        return JsonResponse({"error": "Серверде модельді іске қосу қатесі. Біраздан соң қайталап көріңіз."}, status=503)

@lru_cache(maxsize=1)
def _detectra_session():
    model_path = settings.DATA_DIR / "detectra-v1.onnx"
    if not model_path.exists():
        url = "https://huggingface.co/TensorFold/detectra-v1/resolve/main/model.onnx"
        temporary = model_path.with_suffix(".download")
        urllib.request.urlretrieve(url, temporary)
        temporary.replace(model_path)
    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    options.inter_op_num_threads = 1
    options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
    options.enable_cpu_mem_arena = False
    options.enable_mem_pattern = False
    return ort.InferenceSession(str(model_path), sess_options=options, providers=["CPUExecutionProvider"])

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
