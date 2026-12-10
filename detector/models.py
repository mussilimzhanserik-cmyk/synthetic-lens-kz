from django.db import models

class Analysis(models.Model):
    VERDICTS = [("ai", "AI"), ("real", "Real"), ("uncertain", "Uncertain")]
    filename = models.CharField(max_length=200)
    verdict = models.CharField(max_length=10, choices=VERDICTS)
    ai_probability = models.PositiveSmallIntegerField()
    confidence = models.PositiveSmallIntegerField()
    width = models.PositiveIntegerField()
    height = models.PositiveIntegerField()
    file_size = models.PositiveBigIntegerField()
    signals = models.JSONField(default=list)
    method = models.CharField(max_length=20, default="heuristic")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "detector_analysis"
        ordering = ["-id"]

class ActivityLog(models.Model):
    action = models.CharField(max_length=100)
    details = models.JSONField(default=dict)
    ip_address = models.CharField(max_length=100, blank=True)
    user_agent = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "detector_activitylog"
        ordering = ["-id"]
