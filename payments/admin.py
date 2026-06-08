from django.contrib import admin

from .models import (
    BankConnectionSession,
    CheckoutSessionRecord,
    InvoiceRecord,
    LinkedObject,
    PaymentIntentRecord,
    PaymentMethod,
    Project,
    ProjectUser,
    RefundRecord,
    SetupIntentRecord,
    WebhookEvent,
)


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ('id', 'name', 'slug', 'is_active', 'created_at')
    search_fields = ('name', 'slug')


@admin.register(ProjectUser)
class ProjectUserAdmin(admin.ModelAdmin):
    list_display = ('id', 'project', 'external_user_id', 'email', 'stripe_customer_id', 'is_active')
    search_fields = ('external_user_id', 'email', 'stripe_customer_id')
    list_filter = ('project', 'is_active')


@admin.register(LinkedObject)
class LinkedObjectAdmin(admin.ModelAdmin):
    list_display = ('id', 'project', 'project_user', 'app_label', 'model_name', 'object_id', 'relation')
    search_fields = ('app_label', 'model_name', 'object_id', 'relation')
    list_filter = ('project', 'app_label', 'model_name')


@admin.register(PaymentMethod)
class PaymentMethodAdmin(admin.ModelAdmin):
    list_display = ('id', 'project', 'project_user', 'stripe_payment_method_id', 'type', 'card_brand', 'card_last4', 'is_default', 'is_active')
    search_fields = ('stripe_payment_method_id', 'card_last4', 'bank_last4')
    list_filter = ('project', 'type', 'is_default', 'is_active')


for model in [SetupIntentRecord, CheckoutSessionRecord, PaymentIntentRecord, InvoiceRecord, BankConnectionSession, RefundRecord, WebhookEvent]:
    admin.site.register(model)
