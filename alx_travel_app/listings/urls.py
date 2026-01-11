# listings/urls.py

from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    ListingViewSet, BookingViewSet,
    InitiatePaymentView, VerifyPaymentView, PaymentCallbackView
)

router = DefaultRouter()
router.register(r'listings', ListingViewSet)
router.register(r'bookings', BookingViewSet)

urlpatterns = [
    path('api/', include(router.urls)),
    path('initiate-payment/', InitiatePaymentView.as_view(), name='initiate-payment'),
    path('verify-payment/<str:tx_ref>/', VerifyPaymentView.as_view(), name='verify-payment'),
    path('payment-callback/', PaymentCallbackView.as_view(), name='payment-callback'),
    # Add a simple return view or frontend route
    path('payment-return/', lambda request: JsonResponse({"message": "Return from Chapa"}), name='payment-return'),

]