
from .serializers import ListingSerializer, BookingSerializer
import uuid
import requests
from django.conf import settings
from django.urls import reverse
from django.http import JsonResponse
from rest_framework import viewsets
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from .models import Listing, Booking, Payment
from .models import Booking
from .serializers import BookingSerializer
from .tasks import send_booking_confirmation_email
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator

class ListingViewSet(viewsets.ModelViewSet):
    queryset = Listing.objects.all()
    serializer_class = ListingSerializer


class BookingViewSet(viewsets.ModelViewSet):
    queryset = Booking.objects.all()
    serializer_class = BookingSerializer

class InitiatePaymentView(APIView):
    """
    API endpoint to initiate payment for a booking.
    POST data: {
        "booking_id": 1,
        "first_name": "John",
        "last_name": "Doe"
    }
    (email and amount are taken from the Booking model)
    """
    def post(self, request):
        booking_id = request.data.get('booking_id')
        first_name = request.data.get('first_name', '')
        last_name = request.data.get('last_name', '')

        try:
            booking = Booking.objects.get(id=booking_id)
        except Booking.DoesNotExist:
            return Response({"error": "Booking not found"}, status=status.HTTP_404_NOT_FOUND)

        # Prevent double payment
        if hasattr(booking, 'payment') and booking.payment.status != 'Failed':
            return Response({"error": "Payment already initiated for this booking"}, status=status.HTTP_400_BAD_REQUEST)

        # Generate unique tx_ref
        tx_ref = f"tx-{uuid.uuid4().hex[:28]}"

        # Create or update Payment record
        payment, created = Payment.objects.update_or_create(
            booking=booking,
            defaults={
                'amount': booking.total_price,
                'tx_ref': tx_ref,
                'status': 'Pending'
            }
        )

        # Chapa payload
        payload = {
            "amount": str(booking.total_price),
            "currency": "ETB",
            "email": booking.guest_email,
            "first_name": first_name or booking.guest_name.split()[0],
            "last_name": last_name or booking.guest_name.split()[-1] if ' ' in booking.guest_name else '',
            "tx_ref": tx_ref,
            "callback_url": request.build_absolute_uri(reverse('payment-callback')),
            "return_url": request.build_absolute_uri(reverse('payment-return')),  # Frontend success/failure page
            "customization": {
                "title": f"Payment for {booking.listing.title}",
                "description": "Travel booking payment"
            }
        }

        headers = {
            "Authorization": f"Bearer {settings.CHAPA_SECRET_KEY}",
            "Content-Type": "application/json"
        }

        try:
            response = requests.post("https://api.chapa.co/v1/transaction/initialize", json=payload, headers=headers)
            response.raise_for_status()
            data = response.json()

            if data.get('status') == 'success':
                checkout_url = data['data']['checkout_url']
                return Response({
                    "message": "Payment initiated",
                    "checkout_url": checkout_url,
                    "tx_ref": tx_ref
                }, status=status.HTTP_200_OK)
            else:
                payment.status = 'Failed'
                payment.save()
                return Response({"error": data.get('message', 'Initialization failed')}, status=status.HTTP_400_BAD_REQUEST)

        except requests.RequestException as e:
            payment.status = 'Failed'
            payment.save()
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class VerifyPaymentView(APIView):
    """
    API endpoint to verify payment status.
    GET /api/verify-payment/<tx_ref>/
    """
    def get(self, request, tx_ref):
        try:
            payment = Payment.objects.get(tx_ref=tx_ref)
        except Payment.DoesNotExist:
            return Response({"error": "Payment not found"}, status=status.HTTP_404_NOT_FOUND)

        headers = {
            "Authorization": f"Bearer {settings.CHAPA_SECRET_KEY}"
        }

        try:
            response = requests.get(f"https://api.chapa.co/v1/transaction/verify/{tx_ref}", headers=headers)
            response.raise_for_status()
            data = response.json()

            if data.get('status') == 'success' and data['data'].get('status') == 'success':
                payment.status = 'Completed'
                payment.chapa_transaction_id = data['data'].get('id')
                payment.save()

                # TODO: Trigger confirmation email here (with Celery)
                return Response({
                    "message": "Payment successful",
                    "status": "Completed",
                    "booking_id": payment.booking.id
                })
            else:
                payment.status = 'Failed'
                payment.save()
                return Response({"message": "Payment failed", "status": "Failed"}, status=status.HTTP_400_BAD_REQUEST)

        except requests.RequestException as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


# Optional: Server-side callback (for extra security, though verification is manual)


@method_decorator(csrf_exempt, name='dispatch')
class PaymentCallbackView(APIView):
    def post(self, request):
        # Chapa sends POST to callback_url with tx_ref and status
        tx_ref = request.data.get('tx_ref') or request.POST.get('tx_ref')
        if tx_ref:
            # You can optionally verify here automatically
            # But main verification should still be done by frontend calling VerifyPaymentView
            return JsonResponse({"status": "received"})
        return JsonResponse({"error": "invalid"}, status=400)
class BookingViewSet(viewsets.ModelViewSet):
    queryset = Booking.objects.all()
    serializer_class = BookingSerializer

    def perform_create(self, serializer):
        booking = serializer.save()

        # Adjust according to your model fields:
        # - If booking.user is the guest user object and it has email:
        guest_email = getattr(booking.user, "email", None)

        if guest_email:
            send_booking_confirmation_email.delay(
                to_email=guest_email,
                booking_reference=str(getattr(booking, "id", "")),
            )