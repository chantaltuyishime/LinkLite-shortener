from rest_framework import serializers
from .models import Link

class LinkSerializer(serializers.ModelSerializer):
    total_clicks = serializers.SerializerMethodField()

    class Meta:
        model = Link
        fields = ["id", "code", "target_url", "owner_id", "created_at", "total_clicks"]
        read_only_fields = ["id", "owner_id", "total_clicks"]

    def get_total_clicks(self, obj):
        if hasattr(obj, "click_count"):
            return obj.click_count
        return obj.clicks.count()
