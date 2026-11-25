from django.db import models


class LoginAttemptBucket(models.Model):
    key = models.CharField(max_length=100, primary_key=True)
    attempts = models.PositiveSmallIntegerField()
    expires_at = models.DateTimeField(db_index=True)
