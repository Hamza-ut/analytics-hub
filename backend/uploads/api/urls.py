from rest_framework.routers import SimpleRouter

from . import views

app_name = "uploads"

router = SimpleRouter()


router.register("files", views.FileViewSet, basename="file")


urlpatterns = []

urlpatterns += router.urls
