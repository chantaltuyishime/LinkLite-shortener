import re
import uuid
from django.core.exceptions import ValidationError
from django.db import models

def validate_code(value):
    if not re.fullmatch(r"[A-Za-z0-9_-]{3,30}", value):
        raise ValidationError("Code must contain 3-30 letters, numbers, hyphens or underscores.")

class Link(models.Model):
    code = models.CharField(max_length=30, unique=True, validators=[validate_code])
    target_url = models.URLField(max_length=2048)
    owner_id = models.UUIDField(db_index=True, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ["-id"]
        db_table = "links"

class Click(models.Model):
    link = models.ForeignKey(Link, related_name="clicks", on_delete=models.CASCADE)
    clicked_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "clicks"
