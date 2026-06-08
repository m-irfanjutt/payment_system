from django.conf import settings
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from rest_framework import status
from rest_framework.views import APIView
import stripe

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
from .responses import error, success
from .serializers import (
    AttachPaymentMethodSerializer,
    BankConnectionCreateSerializer,
    BankConnectionSessionSerializer,
    CheckoutSessionCreateSerializer,
    CheckoutSessionRecordSerializer,
    InvoiceActionSerializer,
    InvoiceCreateSerializer,
    InvoiceRecordSerializer,
    LinkedObjectSerializer,
    PaymentIntentCreateSerializer,
    PaymentIntentRecordSerializer,
    PaymentMethodSerializer,
    ProjectSerializer,
    ProjectUserSerializer,
    RefundCreateSerializer,
    RefundRecordSerializer,
    SetupIntentCreateSerializer,
    SetupIntentRecordSerializer,
)
from .stripe_service import (
    StripeServiceError,
    extract_payment_method_fields,
    get_or_create_customer,
    stripe_call,
    stripe_object_to_dict,
)


def serializer_error_response(serializer):
    return error('Validation error.', serializer.errors, status.HTTP_400_BAD_REQUEST)


def stripe_error_response(exc):
    return error(exc.message, exc.data, exc.status_code)


def sync_payment_method(project_user, stripe_payment_method, make_default=False):
    fields = extract_payment_method_fields(stripe_payment_method)
    stripe_payment_method_id = fields.pop('stripe_payment_method_id')
    if not stripe_payment_method_id:
        raise StripeServiceError('Stripe payment method payload did not include an id.', status.HTTP_502_BAD_GATEWAY)
    fields['project'] = project_user.project
    fields['project_user'] = project_user
    fields['is_active'] = True
    payment_method, _ = PaymentMethod.objects.update_or_create(
        stripe_payment_method_id=stripe_payment_method_id,
        defaults=fields,
    )
    if make_default:
        PaymentMethod.objects.filter(project=project_user.project, project_user=project_user).exclude(pk=payment_method.pk).update(is_default=False)
        payment_method.is_default = True
        payment_method.save(update_fields=['is_default', 'updated_at'])
    return payment_method


def sync_checkout_session(project, project_user, linked_object, session):
    raw = stripe_object_to_dict(session)
    stripe_session_id = raw.get('id')
    if not stripe_session_id:
        raise StripeServiceError('Stripe checkout session payload did not include an id.', status.HTTP_502_BAD_GATEWAY)
    record, _ = CheckoutSessionRecord.objects.update_or_create(
        stripe_checkout_session_id=stripe_session_id,
        defaults={
            'project': project,
            'project_user': project_user,
            'linked_object': linked_object,
            'stripe_payment_intent_id': raw.get('payment_intent') or '',
            'mode': raw.get('mode') or 'payment',
            'status': raw.get('status') or '',
            'payment_status': raw.get('payment_status') or '',
            'amount_total': raw.get('amount_total'),
            'currency': raw.get('currency') or '',
            'url': raw.get('url') or '',
            'raw': raw,
        },
    )
    return record


def sync_payment_intent(project, project_user, linked_object, payment_intent):
    raw = stripe_object_to_dict(payment_intent)
    stripe_payment_intent_id = raw.get('id')
    if not stripe_payment_intent_id:
        raise StripeServiceError('Stripe payment intent payload did not include an id.', status.HTTP_502_BAD_GATEWAY)
    record, _ = PaymentIntentRecord.objects.update_or_create(
        stripe_payment_intent_id=stripe_payment_intent_id,
        defaults={
            'project': project,
            'project_user': project_user,
            'linked_object': linked_object,
            'status': raw.get('status') or '',
            'amount': raw.get('amount') or 0,
            'currency': raw.get('currency') or '',
            'raw': raw,
        },
    )
    return record


def sync_invoice(project_user, linked_object, invoice):
    raw = stripe_object_to_dict(invoice)
    stripe_invoice_id = raw.get('id')
    if not stripe_invoice_id:
        raise StripeServiceError('Stripe invoice payload did not include an id.', status.HTTP_502_BAD_GATEWAY)
    record, _ = InvoiceRecord.objects.update_or_create(
        stripe_invoice_id=stripe_invoice_id,
        defaults={
            'project': project_user.project,
            'project_user': project_user,
            'linked_object': linked_object,
            'status': raw.get('status') or '',
            'collection_method': raw.get('collection_method') or '',
            'hosted_invoice_url': raw.get('hosted_invoice_url') or '',
            'invoice_pdf': raw.get('invoice_pdf') or '',
            'amount_due': raw.get('amount_due'),
            'amount_paid': raw.get('amount_paid'),
            'currency': raw.get('currency') or '',
            'raw': raw,
        },
    )
    return record


def sync_refund(project, project_user, refund_obj):
    raw = stripe_object_to_dict(refund_obj)
    stripe_refund_id = raw.get('id')
    if not stripe_refund_id:
        raise StripeServiceError('Stripe refund payload did not include an id.', status.HTTP_502_BAD_GATEWAY)
    record, _ = RefundRecord.objects.update_or_create(
        stripe_refund_id=stripe_refund_id,
        defaults={
            'project': project,
            'project_user': project_user,
            'stripe_payment_intent_id': raw.get('payment_intent') or '',
            'amount': raw.get('amount'),
            'currency': raw.get('currency') or '',
            'status': raw.get('status') or '',
            'reason': raw.get('reason') or '',
            'raw': raw,
        },
    )
    return record


class ProjectAPIView(APIView):
    def get(self, request):
        queryset = Project.objects.all().order_by('-created_at')
        return success('Projects fetched.', ProjectSerializer(queryset, many=True).data)

    def post(self, request):
        serializer = ProjectSerializer(data=request.data)
        if not serializer.is_valid():
            return serializer_error_response(serializer)
        project = serializer.save()
        return success('Project created.', ProjectSerializer(project).data, status.HTTP_201_CREATED)


class ProjectDetailAPIView(APIView):
    def get(self, request, pk):
        project = get_object_or_404(Project, pk=pk)
        return success('Project fetched.', ProjectSerializer(project).data)

    def put(self, request, pk):
        project = get_object_or_404(Project, pk=pk)
        serializer = ProjectSerializer(project, data=request.data, partial=True)
        if not serializer.is_valid():
            return serializer_error_response(serializer)
        project = serializer.save()
        return success('Project updated.', ProjectSerializer(project).data)

    def delete(self, request, pk):
        project = get_object_or_404(Project, pk=pk)
        project.delete()
        return success('Project deleted.')


class ProjectUserAPIView(APIView):
    def get(self, request):
        queryset = ProjectUser.objects.select_related('project').all().order_by('-created_at')
        project_id = request.query_params.get('project')
        if project_id:
            queryset = queryset.filter(project_id=project_id)
        return success('Project users fetched.', ProjectUserSerializer(queryset, many=True).data)

    def post(self, request):
        serializer = ProjectUserSerializer(data=request.data)
        if not serializer.is_valid():
            return serializer_error_response(serializer)
        try:
            with transaction.atomic():
                project_user = serializer.save()
                get_or_create_customer(project_user)
        except StripeServiceError as exc:
            return stripe_error_response(exc)
        project_user.refresh_from_db()
        return success('Project user created.', ProjectUserSerializer(project_user).data, status.HTTP_201_CREATED)


class ProjectUserDetailAPIView(APIView):
    def get(self, request, pk):
        project_user = get_object_or_404(ProjectUser.objects.select_related('project'), pk=pk)
        return success('Project user fetched.', ProjectUserSerializer(project_user).data)

    def put(self, request, pk):
        project_user = get_object_or_404(ProjectUser.objects.select_related('project'), pk=pk)
        serializer = ProjectUserSerializer(project_user, data=request.data, partial=True)
        if not serializer.is_valid():
            return serializer_error_response(serializer)
        try:
            with transaction.atomic():
                project_user = serializer.save()
                if not project_user.stripe_customer_id:
                    return success('Project user updated.', ProjectUserSerializer(project_user).data)
                stripe_call(
                    stripe.Customer.modify,
                    project_user.stripe_customer_id,
                    email=project_user.email or None,
                    name=project_user.name or None,
                    metadata={**project_user.metadata, 'project_user_id': str(project_user.id)},
                )
        except StripeServiceError as exc:
            return stripe_error_response(exc)
        return success('Project user updated.', ProjectUserSerializer(project_user).data)

    def delete(self, request, pk):
        project_user = get_object_or_404(ProjectUser, pk=pk)
        project_user.is_active = False
        project_user.save(update_fields=['is_active', 'updated_at'])
        return success('Project user deactivated.')


class LinkedObjectAPIView(APIView):
    def get(self, request):
        queryset = LinkedObject.objects.select_related('project', 'project_user').all().order_by('-created_at')
        project_id = request.query_params.get('project')
        if project_id:
            queryset = queryset.filter(project_id=project_id)
        return success('Linked objects fetched.', LinkedObjectSerializer(queryset, many=True).data)

    def post(self, request):
        serializer = LinkedObjectSerializer(data=request.data)
        if not serializer.is_valid():
            return serializer_error_response(serializer)
        linked_object = serializer.save()
        return success('Linked object created.', LinkedObjectSerializer(linked_object).data, status.HTTP_201_CREATED)


class LinkedObjectDetailAPIView(APIView):
    def get(self, request, pk):
        linked_object = get_object_or_404(LinkedObject, pk=pk)
        return success('Linked object fetched.', LinkedObjectSerializer(linked_object).data)

    def put(self, request, pk):
        linked_object = get_object_or_404(LinkedObject, pk=pk)
        serializer = LinkedObjectSerializer(linked_object, data=request.data, partial=True)
        if not serializer.is_valid():
            return serializer_error_response(serializer)
        linked_object = serializer.save()
        return success('Linked object updated.', LinkedObjectSerializer(linked_object).data)

    def delete(self, request, pk):
        linked_object = get_object_or_404(LinkedObject, pk=pk)
        linked_object.delete()
        return success('Linked object deleted.')


class SetupIntentAPIView(APIView):
    def get(self, request):
        queryset = SetupIntentRecord.objects.select_related('project', 'project_user').all().order_by('-created_at')
        project_user_id = request.query_params.get('project_user')
        if project_user_id:
            queryset = queryset.filter(project_user_id=project_user_id)
        return success('Setup intents fetched.', SetupIntentRecordSerializer(queryset, many=True).data)

    def post(self, request):
        serializer = SetupIntentCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return serializer_error_response(serializer)
        data = serializer.validated_data
        project_user = data['project_user']
        try:
            customer = get_or_create_customer(project_user)
            payload = {
                'customer': customer.id,
                'usage': data['usage'],
                'metadata': data.get('metadata') or {},
            }
            if data.get('payment_method_types'):
                payload['payment_method_types'] = data['payment_method_types']
            else:
                payload['automatic_payment_methods'] = data.get('automatic_payment_methods') or {'enabled': True}
            setup_intent = stripe_call(stripe.SetupIntent.create, **payload)
        except StripeServiceError as exc:
            return stripe_error_response(exc)
        raw = stripe_object_to_dict(setup_intent)
        record = SetupIntentRecord.objects.create(
            project=project_user.project,
            project_user=project_user,
            stripe_setup_intent_id=raw.get('id'),
            client_secret=raw.get('client_secret') or '',
            status=raw.get('status') or '',
            usage=raw.get('usage') or data['usage'],
            raw=raw,
        )
        return success('Setup intent created.', SetupIntentRecordSerializer(record).data, status.HTTP_201_CREATED)


class PaymentMethodAPIView(APIView):
    def get(self, request):
        queryset = PaymentMethod.objects.select_related('project', 'project_user').filter(is_active=True).order_by('-is_default', '-created_at')
        project_user_id = request.query_params.get('project_user')
        project_id = request.query_params.get('project')
        if project_user_id:
            queryset = queryset.filter(project_user_id=project_user_id)
        if project_id:
            queryset = queryset.filter(project_id=project_id)
        return success('Payment methods fetched.', PaymentMethodSerializer(queryset, many=True).data)

    def post(self, request):
        serializer = AttachPaymentMethodSerializer(data=request.data)
        if not serializer.is_valid():
            return serializer_error_response(serializer)
        data = serializer.validated_data
        project_user = data['project_user']
        try:
            customer = get_or_create_customer(project_user)
            stripe_payment_method = stripe_call(stripe.PaymentMethod.attach, data['payment_method_id'], customer=customer.id)
            if data['make_default']:
                stripe_call(stripe.Customer.modify, customer.id, invoice_settings={'default_payment_method': data['payment_method_id']})
        except StripeServiceError as exc:
            return stripe_error_response(exc)
        payment_method = sync_payment_method(project_user, stripe_payment_method, data['make_default'])
        return success('Payment method attached.', PaymentMethodSerializer(payment_method).data, status.HTTP_201_CREATED)


class PaymentMethodDetailAPIView(APIView):
    def get(self, request, pk):
        payment_method = get_object_or_404(PaymentMethod, pk=pk, is_active=True)
        return success('Payment method fetched.', PaymentMethodSerializer(payment_method).data)

    def put(self, request, pk):
        payment_method = get_object_or_404(PaymentMethod.objects.select_related('project_user'), pk=pk, is_active=True)
        try:
            customer = get_or_create_customer(payment_method.project_user)
            stripe_call(stripe.Customer.modify, customer.id, invoice_settings={'default_payment_method': payment_method.stripe_payment_method_id})
        except StripeServiceError as exc:
            return stripe_error_response(exc)
        with transaction.atomic():
            PaymentMethod.objects.filter(project=payment_method.project, project_user=payment_method.project_user).exclude(pk=payment_method.pk).update(is_default=False)
            payment_method.is_default = True
            payment_method.save(update_fields=['is_default', 'updated_at'])
        return success('Payment method set as default.', PaymentMethodSerializer(payment_method).data)

    def delete(self, request, pk):
        payment_method = get_object_or_404(PaymentMethod, pk=pk, is_active=True)
        try:
            stripe_call(stripe.PaymentMethod.detach, payment_method.stripe_payment_method_id)
        except StripeServiceError as exc:
            return stripe_error_response(exc)
        payment_method.is_active = False
        payment_method.is_default = False
        payment_method.save(update_fields=['is_active', 'is_default', 'updated_at'])
        return success('Payment method detached.')


class CheckoutSessionAPIView(APIView):
    def get(self, request):
        queryset = CheckoutSessionRecord.objects.select_related('project', 'project_user', 'linked_object').all().order_by('-created_at')
        project_id = request.query_params.get('project')
        project_user_id = request.query_params.get('project_user')
        if project_id:
            queryset = queryset.filter(project_id=project_id)
        if project_user_id:
            queryset = queryset.filter(project_user_id=project_user_id)
        return success('Checkout sessions fetched.', CheckoutSessionRecordSerializer(queryset, many=True).data)

    def post(self, request):
        serializer = CheckoutSessionCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return serializer_error_response(serializer)
        data = serializer.validated_data
        project = data['project']
        project_user = data.get('project_user')
        linked_object = data.get('linked_object')
        try:
            payload = {
                'mode': data['mode'],
                'success_url': data.get('success_url') or settings.FRONTEND_SUCCESS_URL,
                'cancel_url': data.get('cancel_url') or settings.FRONTEND_CANCEL_URL,
                'metadata': {
                    **(data.get('metadata') or {}),
                    'project_id': str(project.id),
                    'project_slug': project.slug,
                    'project_user_id': str(project_user.id) if project_user else '',
                    'linked_object_id': str(linked_object.id) if linked_object else '',
                },
            }
            if project_user:
                customer = get_or_create_customer(project_user)
                payload['customer'] = customer.id
            elif data.get('customer_creation'):
                payload['customer_creation'] = data['customer_creation']
            if data.get('line_items'):
                payload['line_items'] = data['line_items']
            elif data['mode'] == 'payment':
                payload['line_items'] = [
                    {
                        'price_data': {
                            'currency': data['currency'],
                            'product_data': {'name': data['name']},
                            'unit_amount': data['amount'],
                        },
                        'quantity': data.get('quantity') or 1,
                    }
                ]
            for optional_key in ['payment_method_types', 'payment_intent_data', 'subscription_data']:
                if data.get(optional_key):
                    payload[optional_key] = data[optional_key]
            session = stripe_call(stripe.checkout.Session.create, **payload)
        except StripeServiceError as exc:
            return stripe_error_response(exc)
        record = sync_checkout_session(project, project_user, linked_object, session)
        return success('Checkout session created.', CheckoutSessionRecordSerializer(record).data, status.HTTP_201_CREATED)


class CheckoutSessionDetailAPIView(APIView):
    def get(self, request, pk):
        record = get_object_or_404(CheckoutSessionRecord, pk=pk)
        try:
            session = stripe_call(stripe.checkout.Session.retrieve, record.stripe_checkout_session_id)
        except StripeServiceError as exc:
            return stripe_error_response(exc)
        record = sync_checkout_session(record.project, record.project_user, record.linked_object, session)
        return success('Checkout session fetched.', CheckoutSessionRecordSerializer(record).data)

    def delete(self, request, pk):
        record = get_object_or_404(CheckoutSessionRecord, pk=pk)
        try:
            session = stripe_call(stripe.checkout.Session.expire, record.stripe_checkout_session_id)
        except StripeServiceError as exc:
            return stripe_error_response(exc)
        record = sync_checkout_session(record.project, record.project_user, record.linked_object, session)
        return success('Checkout session expired.', CheckoutSessionRecordSerializer(record).data)


class PaymentIntentAPIView(APIView):
    def get(self, request):
        queryset = PaymentIntentRecord.objects.select_related('project', 'project_user', 'linked_object').all().order_by('-created_at')
        project_id = request.query_params.get('project')
        if project_id:
            queryset = queryset.filter(project_id=project_id)
        return success('Payment intents fetched.', PaymentIntentRecordSerializer(queryset, many=True).data)

    def post(self, request):
        serializer = PaymentIntentCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return serializer_error_response(serializer)
        data = serializer.validated_data
        project_user = data.get('project_user')
        try:
            payload = {
                'amount': data['amount'],
                'currency': data['currency'],
                'metadata': {
                    **(data.get('metadata') or {}),
                    'project_id': str(data['project'].id),
                    'project_user_id': str(project_user.id) if project_user else '',
                    'linked_object_id': str(data['linked_object'].id) if data.get('linked_object') else '',
                },
                'confirm': data.get('confirm', False),
            }
            if project_user:
                payload['customer'] = get_or_create_customer(project_user).id
            for optional_key in ['payment_method', 'capture_method', 'setup_future_usage', 'description']:
                if data.get(optional_key):
                    payload[optional_key] = data[optional_key]
            payment_intent = stripe_call(stripe.PaymentIntent.create, **payload)
        except StripeServiceError as exc:
            return stripe_error_response(exc)
        record = sync_payment_intent(data['project'], project_user, data.get('linked_object'), payment_intent)
        return success('Payment intent created.', PaymentIntentRecordSerializer(record).data, status.HTTP_201_CREATED)


class PaymentIntentDetailAPIView(APIView):
    def get(self, request, pk):
        record = get_object_or_404(PaymentIntentRecord, pk=pk)
        try:
            payment_intent = stripe_call(stripe.PaymentIntent.retrieve, record.stripe_payment_intent_id)
        except StripeServiceError as exc:
            return stripe_error_response(exc)
        record = sync_payment_intent(record.project, record.project_user, record.linked_object, payment_intent)
        return success('Payment intent fetched.', PaymentIntentRecordSerializer(record).data)

    def put(self, request, pk):
        record = get_object_or_404(PaymentIntentRecord, pk=pk)
        action = request.data.get('action')
        try:
            if action == 'capture':
                payment_intent = stripe_call(stripe.PaymentIntent.capture, record.stripe_payment_intent_id)
                message = 'Payment intent captured.'
            elif action == 'cancel':
                payment_intent = stripe_call(stripe.PaymentIntent.cancel, record.stripe_payment_intent_id)
                message = 'Payment intent canceled.'
            else:
                return error('Invalid action. Use capture or cancel.', status_code=status.HTTP_400_BAD_REQUEST)
        except StripeServiceError as exc:
            return stripe_error_response(exc)
        record = sync_payment_intent(record.project, record.project_user, record.linked_object, payment_intent)
        return success(message, PaymentIntentRecordSerializer(record).data)


class InvoiceAPIView(APIView):
    def get(self, request):
        queryset = InvoiceRecord.objects.select_related('project', 'project_user', 'linked_object').all().order_by('-created_at')
        project_id = request.query_params.get('project')
        project_user_id = request.query_params.get('project_user')
        if project_id:
            queryset = queryset.filter(project_id=project_id)
        if project_user_id:
            queryset = queryset.filter(project_user_id=project_user_id)
        return success('Invoices fetched.', InvoiceRecordSerializer(queryset, many=True).data)

    def post(self, request):
        serializer = InvoiceCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return serializer_error_response(serializer)
        data = serializer.validated_data
        project_user = data['project_user']
        linked_object = data.get('linked_object')
        try:
            customer = get_or_create_customer(project_user)
            metadata = {
                **(data.get('metadata') or {}),
                'project_id': str(project_user.project_id),
                'project_user_id': str(project_user.id),
                'linked_object_id': str(linked_object.id) if linked_object else '',
            }
            for item in data['items']:
                stripe_call(stripe.InvoiceItem.create, customer=customer.id, metadata=metadata, **item)
            invoice_payload = {
                'customer': customer.id,
                'collection_method': data['collection_method'],
                'auto_advance': data['auto_advance'],
                'metadata': metadata,
            }
            if data.get('description'):
                invoice_payload['description'] = data['description']
            if data['collection_method'] == 'send_invoice':
                invoice_payload['days_until_due'] = data.get('days_until_due') or 7
            invoice = stripe_call(stripe.Invoice.create, **invoice_payload)
        except StripeServiceError as exc:
            return stripe_error_response(exc)
        record = sync_invoice(project_user, linked_object, invoice)
        return success('Invoice created.', InvoiceRecordSerializer(record).data, status.HTTP_201_CREATED)


class InvoiceDetailAPIView(APIView):
    def get(self, request, pk):
        record = get_object_or_404(InvoiceRecord, pk=pk)
        try:
            invoice = stripe_call(stripe.Invoice.retrieve, record.stripe_invoice_id)
        except StripeServiceError as exc:
            return stripe_error_response(exc)
        record = sync_invoice(record.project_user, record.linked_object, invoice)
        return success('Invoice fetched.', InvoiceRecordSerializer(record).data)

    def put(self, request, pk):
        record = get_object_or_404(InvoiceRecord, pk=pk)
        serializer = InvoiceActionSerializer(data=request.data)
        if not serializer.is_valid():
            return serializer_error_response(serializer)
        action = serializer.validated_data['action']
        try:
            if action == 'finalize':
                invoice = stripe_call(stripe.Invoice.finalize_invoice, record.stripe_invoice_id)
            elif action == 'pay':
                invoice = stripe_call(stripe.Invoice.pay, record.stripe_invoice_id)
            elif action == 'send':
                invoice = stripe_call(stripe.Invoice.send_invoice, record.stripe_invoice_id)
            elif action == 'void':
                invoice = stripe_call(stripe.Invoice.void_invoice, record.stripe_invoice_id)
            elif action == 'mark_uncollectible':
                invoice = stripe_call(stripe.Invoice.mark_uncollectible, record.stripe_invoice_id)
            elif action == 'delete':
                invoice = stripe_call(stripe.Invoice.delete, record.stripe_invoice_id)
            else:
                return error('Invalid invoice action.', status_code=status.HTTP_400_BAD_REQUEST)
        except StripeServiceError as exc:
            return stripe_error_response(exc)
        record = sync_invoice(record.project_user, record.linked_object, invoice)
        return success(f'Invoice {action} action completed.', InvoiceRecordSerializer(record).data)

    def delete(self, request, pk):
        record = get_object_or_404(InvoiceRecord, pk=pk)
        try:
            invoice = stripe_call(stripe.Invoice.delete, record.stripe_invoice_id)
        except StripeServiceError as exc:
            return stripe_error_response(exc)
        record.raw = stripe_object_to_dict(invoice)
        record.status = 'deleted'
        record.save(update_fields=['raw', 'status', 'updated_at'])
        return success('Invoice deleted.', InvoiceRecordSerializer(record).data)


class BankConnectionAPIView(APIView):
    def get(self, request):
        queryset = BankConnectionSession.objects.select_related('project', 'project_user').all().order_by('-created_at')
        project_user_id = request.query_params.get('project_user')
        if project_user_id:
            queryset = queryset.filter(project_user_id=project_user_id)
        return success('Bank connection sessions fetched.', BankConnectionSessionSerializer(queryset, many=True).data)

    def post(self, request):
        serializer = BankConnectionCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return serializer_error_response(serializer)
        data = serializer.validated_data
        project_user = data['project_user']
        try:
            customer = get_or_create_customer(project_user)
            payload = {
                'account_holder': {'type': 'customer', 'customer': customer.id},
                'permissions': data['permissions'],
            }
            if data.get('filters'):
                payload['filters'] = data['filters']
            if data.get('prefetch'):
                payload['prefetch'] = data['prefetch']
            session = stripe_call(stripe.financial_connections.Session.create, **payload)
        except StripeServiceError as exc:
            return stripe_error_response(exc)
        raw = stripe_object_to_dict(session)
        record = BankConnectionSession.objects.create(
            project=project_user.project,
            project_user=project_user,
            stripe_session_id=raw.get('id'),
            client_secret=raw.get('client_secret') or '',
            permissions=data['permissions'],
            filters=data.get('filters') or {},
            accounts=raw.get('accounts', {}).get('data', []) if isinstance(raw.get('accounts'), dict) else [],
            raw=raw,
        )
        return success('Bank connection session created.', BankConnectionSessionSerializer(record).data, status.HTTP_201_CREATED)


class BankConnectionDetailAPIView(APIView):
    def get(self, request, pk):
        record = get_object_or_404(BankConnectionSession, pk=pk)
        try:
            session = stripe_call(stripe.financial_connections.Session.retrieve, record.stripe_session_id)
        except StripeServiceError as exc:
            return stripe_error_response(exc)
        raw = stripe_object_to_dict(session)
        record.raw = raw
        record.accounts = raw.get('accounts', {}).get('data', []) if isinstance(raw.get('accounts'), dict) else record.accounts
        record.save(update_fields=['raw', 'accounts', 'updated_at'])
        return success('Bank connection session fetched.', BankConnectionSessionSerializer(record).data)

    def delete(self, request, pk):
        record = get_object_or_404(BankConnectionSession, pk=pk)
        account_id = request.query_params.get('account_id')
        if not account_id:
            return error('account_id query parameter is required to disconnect a bank account.', status_code=status.HTTP_400_BAD_REQUEST)
        try:
            disconnected = stripe_call(stripe.financial_connections.Account.disconnect, account_id)
        except StripeServiceError as exc:
            return stripe_error_response(exc)
        raw = stripe_object_to_dict(disconnected)
        record.accounts = [account for account in record.accounts if account.get('id') != account_id]
        record.save(update_fields=['accounts', 'updated_at'])
        return success('Bank account disconnected.', raw)


class RefundAPIView(APIView):
    def get(self, request):
        queryset = RefundRecord.objects.select_related('project', 'project_user').all().order_by('-created_at')
        project_id = request.query_params.get('project')
        if project_id:
            queryset = queryset.filter(project_id=project_id)
        return success('Refunds fetched.', RefundRecordSerializer(queryset, many=True).data)

    def post(self, request):
        serializer = RefundCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return serializer_error_response(serializer)
        data = serializer.validated_data
        try:
            payload = {'payment_intent': data['payment_intent'], 'metadata': data.get('metadata') or {}}
            if data.get('amount'):
                payload['amount'] = data['amount']
            if data.get('reason'):
                payload['reason'] = data['reason']
            refund_obj = stripe_call(stripe.Refund.create, **payload)
        except StripeServiceError as exc:
            return stripe_error_response(exc)
        record = sync_refund(data['project'], data.get('project_user'), refund_obj)
        return success('Refund created.', RefundRecordSerializer(record).data, status.HTTP_201_CREATED)


@method_decorator(csrf_exempt, name='dispatch')
class StripeWebhookAPIView(APIView):
    authentication_classes = []
    permission_classes = []

    def post(self, request):
        payload = request.body
        sig_header = request.META.get('HTTP_STRIPE_SIGNATURE')
        try:
            if settings.STRIPE_WEBHOOK_SECRET:
                event = stripe.Webhook.construct_event(payload, sig_header, settings.STRIPE_WEBHOOK_SECRET)
            else:
                event = request.data
        except ValueError:
            return error('Invalid webhook payload.', status_code=status.HTTP_400_BAD_REQUEST)
        except stripe.error.SignatureVerificationError:
            return error('Invalid webhook signature.', status_code=status.HTTP_400_BAD_REQUEST)

        event_dict = stripe_object_to_dict(event)
        event_id = event_dict.get('id')
        event_type = event_dict.get('type', '')
        if not event_id:
            return error('Webhook event id is required.', status_code=status.HTTP_400_BAD_REQUEST)
        webhook_event, created = WebhookEvent.objects.get_or_create(
            stripe_event_id=event_id,
            defaults={'event_type': event_type, 'payload': event_dict},
        )
        if not created and webhook_event.processed_at:
            return success('Webhook already processed.', {'event_id': event_id})

        try:
            self.process_event(event_dict)
        except StripeServiceError as exc:
            return stripe_error_response(exc)
        webhook_event.event_type = event_type
        webhook_event.payload = event_dict
        webhook_event.mark_processed()
        return success('Webhook processed.', {'event_id': event_id, 'event_type': event_type})

    def process_event(self, event):
        obj = (event.get('data') or {}).get('object') or {}
        metadata = obj.get('metadata') or {}
        project_id = metadata.get('project_id')
        project_user_id = metadata.get('project_user_id')
        linked_object_id = metadata.get('linked_object_id')
        project = Project.objects.filter(pk=project_id).first() if project_id else None
        project_user = ProjectUser.objects.filter(pk=project_user_id).first() if project_user_id else None
        linked_object = LinkedObject.objects.filter(pk=linked_object_id).first() if linked_object_id else None

        event_type = event.get('type', '')
        if event_type.startswith('checkout.session.') and project:
            sync_checkout_session(project, project_user, linked_object, obj)
        elif event_type.startswith('payment_intent.') and project:
            sync_payment_intent(project, project_user, linked_object, obj)
        elif event_type.startswith('invoice.'):
            if not project_user and obj.get('customer'):
                project_user = ProjectUser.objects.filter(stripe_customer_id=obj.get('customer')).first()
            if project_user:
                sync_invoice(project_user, linked_object, obj)
        elif event_type.startswith('payment_method.') and project_user:
            sync_payment_method(project_user, obj, False)
        elif event_type.startswith('charge.refunded') and project:
            refund_data = ((obj.get('refunds') or {}).get('data') or [])
            for refund_obj in refund_data:
                sync_refund(project, project_user, refund_obj)
