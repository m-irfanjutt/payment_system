from rest_framework import serializers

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
)


class ProjectSerializer(serializers.ModelSerializer):
    class Meta:
        model = Project
        fields = ['id', 'name', 'slug', 'description', 'metadata', 'is_active', 'created_at', 'updated_at']
        read_only_fields = ['id', 'created_at', 'updated_at']


class ProjectUserSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProjectUser
        fields = ['id', 'project', 'external_user_id', 'email', 'name', 'stripe_customer_id', 'metadata', 'is_active', 'created_at', 'updated_at']
        read_only_fields = ['id', 'stripe_customer_id', 'created_at', 'updated_at']


class LinkedObjectSerializer(serializers.ModelSerializer):
    class Meta:
        model = LinkedObject
        fields = ['id', 'project', 'project_user', 'app_label', 'model_name', 'object_id', 'relation', 'metadata', 'created_at', 'updated_at']
        read_only_fields = ['id', 'created_at', 'updated_at']

    def validate(self, attrs):
        project = attrs.get('project') or getattr(self.instance, 'project', None)
        project_user = attrs.get('project_user') or getattr(self.instance, 'project_user', None)
        if project and project_user and project_user.project_id != project.id:
            raise serializers.ValidationError('project_user must belong to project.')
        return attrs


class PaymentMethodSerializer(serializers.ModelSerializer):
    class Meta:
        model = PaymentMethod
        fields = [
            'id', 'project', 'project_user', 'stripe_payment_method_id', 'type', 'billing_details',
            'card_brand', 'card_last4', 'card_exp_month', 'card_exp_year', 'bank_name', 'bank_last4',
            'is_default', 'is_active', 'raw', 'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'project', 'type', 'billing_details', 'card_brand', 'card_last4', 'card_exp_month', 'card_exp_year', 'bank_name', 'bank_last4', 'is_default', 'is_active', 'raw', 'created_at', 'updated_at']


class AttachPaymentMethodSerializer(serializers.Serializer):
    project_user = serializers.PrimaryKeyRelatedField(queryset=ProjectUser.objects.select_related('project').all())
    payment_method_id = serializers.CharField(max_length=255)
    make_default = serializers.BooleanField(default=False)


class SetupIntentCreateSerializer(serializers.Serializer):
    project_user = serializers.PrimaryKeyRelatedField(queryset=ProjectUser.objects.select_related('project').all())
    usage = serializers.ChoiceField(choices=['off_session', 'on_session'], default='off_session')
    payment_method_types = serializers.ListField(child=serializers.CharField(), required=False)
    automatic_payment_methods = serializers.JSONField(required=False)
    metadata = serializers.JSONField(required=False)

    def validate_metadata(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError('metadata must be an object.')
        return value


class SetupIntentRecordSerializer(serializers.ModelSerializer):
    class Meta:
        model = SetupIntentRecord
        fields = ['id', 'project', 'project_user', 'stripe_setup_intent_id', 'client_secret', 'status', 'usage', 'raw', 'created_at', 'updated_at']
        read_only_fields = fields


class CheckoutSessionCreateSerializer(serializers.Serializer):
    project = serializers.PrimaryKeyRelatedField(queryset=Project.objects.all())
    project_user = serializers.PrimaryKeyRelatedField(queryset=ProjectUser.objects.select_related('project').all(), required=False, allow_null=True)
    linked_object = serializers.PrimaryKeyRelatedField(queryset=LinkedObject.objects.all(), required=False, allow_null=True)
    mode = serializers.ChoiceField(choices=['payment', 'setup', 'subscription'], default='payment')
    line_items = serializers.ListField(child=serializers.JSONField(), required=False)
    success_url = serializers.URLField(required=False)
    cancel_url = serializers.URLField(required=False)
    currency = serializers.CharField(required=False, max_length=10)
    amount = serializers.IntegerField(required=False, min_value=1)
    name = serializers.CharField(required=False, max_length=255)
    quantity = serializers.IntegerField(required=False, min_value=1, default=1)
    payment_method_types = serializers.ListField(child=serializers.CharField(), required=False)
    payment_intent_data = serializers.JSONField(required=False)
    subscription_data = serializers.JSONField(required=False)
    customer_creation = serializers.ChoiceField(choices=['always', 'if_required'], required=False)
    metadata = serializers.JSONField(required=False)

    def validate(self, attrs):
        mode = attrs['mode']
        if mode == 'setup' and attrs.get('line_items'):
            raise serializers.ValidationError('line_items are not used with setup mode.')
        if mode == 'subscription' and not attrs.get('line_items'):
            raise serializers.ValidationError('subscription mode requires line_items with recurring prices.')
        if mode == 'payment' and not attrs.get('line_items') and not (attrs.get('amount') and attrs.get('currency') and attrs.get('name')):
            raise serializers.ValidationError('Provide either line_items or amount, currency, and name.')
        project_user = attrs.get('project_user')
        if project_user and project_user.project_id != attrs['project'].id:
            raise serializers.ValidationError('project_user must belong to project.')
        linked_object = attrs.get('linked_object')
        if linked_object and linked_object.project_id != attrs['project'].id:
            raise serializers.ValidationError('linked_object must belong to project.')
        return attrs

    def validate_metadata(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError('metadata must be an object.')
        return value


class CheckoutSessionRecordSerializer(serializers.ModelSerializer):
    class Meta:
        model = CheckoutSessionRecord
        fields = ['id', 'project', 'project_user', 'linked_object', 'stripe_checkout_session_id', 'stripe_payment_intent_id', 'mode', 'status', 'payment_status', 'amount_total', 'currency', 'url', 'raw', 'created_at', 'updated_at']
        read_only_fields = fields


class PaymentIntentCreateSerializer(serializers.Serializer):
    project = serializers.PrimaryKeyRelatedField(queryset=Project.objects.all())
    project_user = serializers.PrimaryKeyRelatedField(queryset=ProjectUser.objects.select_related('project').all(), required=False, allow_null=True)
    linked_object = serializers.PrimaryKeyRelatedField(queryset=LinkedObject.objects.all(), required=False, allow_null=True)
    amount = serializers.IntegerField(min_value=1)
    currency = serializers.CharField(max_length=10)
    payment_method = serializers.CharField(max_length=255, required=False)
    confirm = serializers.BooleanField(default=False)
    capture_method = serializers.ChoiceField(choices=['automatic', 'manual'], required=False)
    setup_future_usage = serializers.ChoiceField(choices=['off_session', 'on_session'], required=False)
    description = serializers.CharField(required=False, allow_blank=True)
    metadata = serializers.JSONField(required=False)

    def validate(self, attrs):
        if attrs.get('confirm') and not attrs.get('payment_method'):
            raise serializers.ValidationError('payment_method is required when confirm is true.')
        project_user = attrs.get('project_user')
        if project_user and project_user.project_id != attrs['project'].id:
            raise serializers.ValidationError('project_user must belong to project.')
        linked_object = attrs.get('linked_object')
        if linked_object and linked_object.project_id != attrs['project'].id:
            raise serializers.ValidationError('linked_object must belong to project.')
        return attrs

    def validate_metadata(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError('metadata must be an object.')
        return value


class PaymentIntentRecordSerializer(serializers.ModelSerializer):
    class Meta:
        model = PaymentIntentRecord
        fields = ['id', 'project', 'project_user', 'linked_object', 'stripe_payment_intent_id', 'status', 'amount', 'currency', 'raw', 'created_at', 'updated_at']
        read_only_fields = fields


class InvoiceCreateSerializer(serializers.Serializer):
    project_user = serializers.PrimaryKeyRelatedField(queryset=ProjectUser.objects.select_related('project').all())
    linked_object = serializers.PrimaryKeyRelatedField(queryset=LinkedObject.objects.all(), required=False, allow_null=True)
    collection_method = serializers.ChoiceField(choices=['charge_automatically', 'send_invoice'], default='charge_automatically')
    days_until_due = serializers.IntegerField(required=False, min_value=1)
    auto_advance = serializers.BooleanField(default=True)
    description = serializers.CharField(required=False, allow_blank=True)
    metadata = serializers.JSONField(required=False)
    items = serializers.ListField(child=serializers.JSONField(), min_length=1)

    def validate(self, attrs):
        if attrs['collection_method'] == 'send_invoice' and not attrs.get('days_until_due'):
            attrs['days_until_due'] = 7
        linked_object = attrs.get('linked_object')
        if linked_object and linked_object.project_id != attrs['project_user'].project_id:
            raise serializers.ValidationError('linked_object must belong to project_user project.')
        return attrs

    def validate_metadata(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError('metadata must be an object.')
        return value


class InvoiceRecordSerializer(serializers.ModelSerializer):
    class Meta:
        model = InvoiceRecord
        fields = ['id', 'project', 'project_user', 'linked_object', 'stripe_invoice_id', 'status', 'collection_method', 'hosted_invoice_url', 'invoice_pdf', 'amount_due', 'amount_paid', 'currency', 'raw', 'created_at', 'updated_at']
        read_only_fields = fields


class InvoiceActionSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=['finalize', 'pay', 'send', 'void', 'mark_uncollectible', 'delete'])


class BankConnectionCreateSerializer(serializers.Serializer):
    project_user = serializers.PrimaryKeyRelatedField(queryset=ProjectUser.objects.select_related('project').all())
    permissions = serializers.ListField(child=serializers.ChoiceField(choices=['balances', 'transactions', 'ownership', 'payment_method']), required=False)
    filters = serializers.JSONField(required=False)
    prefetch = serializers.ListField(child=serializers.ChoiceField(choices=['balances', 'transactions', 'ownership']), required=False)

    def validate(self, attrs):
        attrs['permissions'] = attrs.get('permissions') or ['payment_method']
        permissions = set(attrs.get('permissions') or [])
        prefetch = set(attrs.get('prefetch') or [])
        missing_permissions = prefetch - permissions
        if missing_permissions:
            missing = ', '.join(sorted(missing_permissions))
            raise serializers.ValidationError(f'prefetch values require matching permissions: {missing}.')
        return attrs


class BankConnectionSessionSerializer(serializers.ModelSerializer):
    class Meta:
        model = BankConnectionSession
        fields = ['id', 'project', 'project_user', 'stripe_session_id', 'client_secret', 'permissions', 'filters', 'accounts', 'raw', 'created_at', 'updated_at']
        read_only_fields = fields


class RefundCreateSerializer(serializers.Serializer):
    project = serializers.PrimaryKeyRelatedField(queryset=Project.objects.all())
    project_user = serializers.PrimaryKeyRelatedField(queryset=ProjectUser.objects.select_related('project').all(), required=False, allow_null=True)
    payment_intent = serializers.CharField(max_length=255)
    amount = serializers.IntegerField(required=False, min_value=1)
    reason = serializers.ChoiceField(choices=['duplicate', 'fraudulent', 'requested_by_customer'], required=False)
    metadata = serializers.JSONField(required=False)

    def validate(self, attrs):
        project_user = attrs.get('project_user')
        if project_user and project_user.project_id != attrs['project'].id:
            raise serializers.ValidationError('project_user must belong to project.')
        return attrs

    def validate_metadata(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError('metadata must be an object.')
        return value


class RefundRecordSerializer(serializers.ModelSerializer):
    class Meta:
        model = RefundRecord
        fields = ['id', 'project', 'project_user', 'stripe_refund_id', 'stripe_payment_intent_id', 'amount', 'currency', 'status', 'reason', 'raw', 'created_at', 'updated_at']
        read_only_fields = fields
