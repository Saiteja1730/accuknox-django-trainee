from django.db import models


class Widget(models.Model):
    """A plain model, used as the signal sender in every proof."""

    name = models.CharField(max_length=100)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class SignalLog(models.Model):
    """Written by the audit receiver every time a Widget is saved."""

    widget_name = models.CharField(max_length=100)
    created = models.BooleanField()
    thread_name = models.CharField(max_length=100)
    in_atomic_block = models.BooleanField()
    logged_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.widget_name} saved by {self.thread_name}"
