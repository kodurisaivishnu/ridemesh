"""Set up Django once before the tests import it. pytest runs this file first.

What Django's own test runner (or pytest-django) would do, in three lines: choose the settings,
load them, and allow the test client's Host header ("testserver").
"""

import os

import django
from django.test.utils import setup_test_environment

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "hello_django.api.settings")
django.setup()
setup_test_environment()  # adds "testserver" to ALLOWED_HOSTS, among other things
