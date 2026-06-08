from django.db import models
from django.utils import timezone


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class Project(TimeStampedModel):
    name = models.CharField(max_length=255)
    slug = models.SlugField(max_length=255, unique=True)
    description = models.TextField(blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return self.name


class ProjectUser(TimeStampedModel):
    project = models.ForeignKey(Project, related_name='project_users', on_delete=models.CASCADE)
    external_user_id = models.CharField(max_length=255)
    email = models.EmailField(blank=True)
    name = models.CharField(max_length=255, blank=True)
    stripe_customer_id = models.CharField(max_length=255, blank=True, db_index=True)
    metadata = models.JSONField(default=dict, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        unique_together = ('project', 'external_user_id')
        indexes = [models.Index(fields=['project', 'external_user_id'])]

    def __str__(self):
        return f'{self.project.slug}:{self.external_user_id}'


class LinkedObject(TimeStampedModel):
    project = models.ForeignKey(Project, related_name='linked_objects', on_delete=models.CASCADE)
    project_user = models.ForeignKey(ProjectUser, related_name='linked_objects', null=True, blank=True, on_delete=models.SET_NULL)
    app_label = models.CharField(max_length=100)
    model_name = models.CharField(max_length=100)
    object_id = models.CharField(max_length=255)
    relation = models.CharField(max_length=100, blank=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        unique_together = ('project', 'app_label', 'model_name', 'object_id', 'relation')
        indexes = [models.Index(fields=['project', 'app_label', 'model_name', 'object_id'])]

    def __str__(self):
        return f'{self.app_label}.{self.model_name}:{self.object_id}'


class PaymentMethod(TimeStampedModel):
    project = models.ForeignKey(Project, related_name='payment_methods', on_delete=models.CASCADE)
    project_user = models.ForeignKey(ProjectUser, related_name='payment_methods', on_delete=models.CASCADE)
    stripe_payment_method_id = models.CharField(max_length=255, unique=True)
    type = models.CharField(max_length=100, blank=True)
    billing_details = models.JSONField(default=dict, blank=True)
    card_brand = models.CharField(max_length=100, blank=True)
    card_last4 = models.CharField(max_length=10, blank=True)
    card_exp_month = models.PositiveSmallIntegerField(null=True, blank=True)
    card_exp_year = models.PositiveSmallIntegerField(null=True, blank=True)
    bank_name = models.CharField(max_length=255, blank=True)
    bank_last4 = models.CharField(max_length=10, blank=True)
    is_default = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    raw = models.JSONField(default=dict, blank=True)

    class Meta:
        indexes = [models.Index(fields=['project', 'project_user', 'is_default'])]

    def __str__(self):
        return self.stripe_payment_method_id


class SetupIntentRecord(TimeStampedModel):
    project = models.ForeignKey(Project, related_name='setup_intents', on_delete=models.CASCADE)
    project_user = models.ForeignKey(ProjectUser, related_name='setup_intents', on_delete=models.CASCADE)
    stripe_setup_intent_id = models.CharField(max_length=255, unique=True)
    client_secret = models.CharField(max_length=500, blank=True)
    status = models.CharField(max_length=100, blank=True)
    usage = models.CharField(max_length=50, blank=True)
    raw = models.JSONField(default=dict, blank=True)


class CheckoutSessionRecord(TimeStampedModel):
    project = models.ForeignKey(Project, related_name='checkout_sessions', on_delete=models.CASCADE)
    project_user = models.ForeignKey(ProjectUser, related_name='checkout_sessions', null=True, blank=True, on_delete=models.SET_NULL)
    linked_object = models.ForeignKey(LinkedObject, related_name='checkout_sessions', null=True, blank=True, on_delete=models.SET_NULL)
    stripe_checkout_session_id = models.CharField(max_length=255, unique=True)
    stripe_payment_intent_id = models.CharField(max_length=255, blank=True, db_index=True)
    mode = models.CharField(max_length=50, default='payment')
    status = models.CharField(max_length=100, blank=True)
    payment_status = models.CharField(max_length=100, blank=True)
    amount_total = models.BigIntegerField(null=True, blank=True)
    currency = models.CharField(max_length=10, blank=True)
    url = models.URLField(max_length=2000, blank=True)
    raw = models.JSONField(default=dict, blank=True)


class PaymentIntentRecord(TimeStampedModel):
    project = models.ForeignKey(Project, related_name='payment_intents', on_delete=models.CASCADE)
    project_user = models.ForeignKey(ProjectUser, related_name='payment_intents', null=True, blank=True, on_delete=models.SET_NULL)
    linked_object = models.ForeignKey(LinkedObject, related_name='payment_intents', null=True, blank=True, on_delete=models.SET_NULL)
    stripe_payment_intent_id = models.CharField(max_length=255, unique=True)
    status = models.CharField(max_length=100, blank=True)
    amount = models.BigIntegerField()
    currency = models.CharField(max_length=10)
    raw = models.JSONField(default=dict, blank=True)


class InvoiceRecord(TimeStampedModel):
    project = models.ForeignKey(Project, related_name='invoices', on_delete=models.CASCADE)
    project_user = models.ForeignKey(ProjectUser, related_name='invoices', on_delete=models.CASCADE)
    linked_object = models.ForeignKey(LinkedObject, related_name='invoices', null=True, blank=True, on_delete=models.SET_NULL)
    stripe_invoice_id = models.CharField(max_length=255, unique=True)
    status = models.CharField(max_length=100, blank=True)
    collection_method = models.CharField(max_length=100, blank=True)
    hosted_invoice_url = models.URLField(max_length=2000, blank=True)
    invoice_pdf = models.URLField(max_length=2000, blank=True)
    amount_due = models.BigIntegerField(null=True, blank=True)
    amount_paid = models.BigIntegerField(null=True, blank=True)
    currency = models.CharField(max_length=10, blank=True)
    raw = models.JSONField(default=dict, blank=True)


class BankConnectionSession(TimeStampedModel):
    project = models.ForeignKey(Project, related_name='bank_connection_sessions', on_delete=models.CASCADE)
    project_user = models.ForeignKey(ProjectUser, related_name='bank_connection_sessions', on_delete=models.CASCADE)
    stripe_session_id = models.CharField(max_length=255, unique=True)
    client_secret = models.CharField(max_length=500, blank=True)
    permissions = models.JSONField(default=list, blank=True)
    filters = models.JSONField(default=dict, blank=True)
    accounts = models.JSONField(default=list, blank=True)
    raw = models.JSONField(default=dict, blank=True)


class RefundRecord(TimeStampedModel):
    project = models.ForeignKey(Project, related_name='refunds', on_delete=models.CASCADE)
    project_user = models.ForeignKey(ProjectUser, related_name='refunds', null=True, blank=True, on_delete=models.SET_NULL)
    stripe_refund_id = models.CharField(max_length=255, unique=True)
    stripe_payment_intent_id = models.CharField(max_length=255, blank=True, db_index=True)
    amount = models.BigIntegerField(null=True, blank=True)
    currency = models.CharField(max_length=10, blank=True)
    status = models.CharField(max_length=100, blank=True)
    reason = models.CharField(max_length=100, blank=True)
    raw = models.JSONField(default=dict, blank=True)


class WebhookEvent(TimeStampedModel):
    stripe_event_id = models.CharField(max_length=255, unique=True)
    event_type = models.CharField(max_length=255)
    processed_at = models.DateTimeField(null=True, blank=True)
    payload = models.JSONField(default=dict, blank=True)

    def mark_processed(self):
        self.processed_at = timezone.now()
        self.save(update_fields=['processed_at', 'updated_at'])
