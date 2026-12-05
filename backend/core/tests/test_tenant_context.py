"""The active tenant must stay inside its own task/thread/request context."""
import asyncio
import threading

from django.test import TestCase

from core.models import Restaurant
from core.tenancy import (
    clear_current_restaurant,
    get_current_restaurant,
    in_request,
    set_current_restaurant,
    tenant_scope,
    tenancy_bypassed,
    unscoped_access,
)


class TenantContextTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.alpha = Restaurant.objects.create(name="Context Alpha")
        cls.beta = Restaurant.objects.create(name="Context Beta")

    def tearDown(self):
        clear_current_restaurant()

    def test_threads_keep_their_own_tenant(self):
        """Two parallel threads never observe each other's restaurant."""
        barrier = threading.Barrier(2, timeout=10)
        seen = {}

        def worker(name, restaurant):
            set_current_restaurant(restaurant)
            barrier.wait()
            seen[name] = get_current_restaurant().pk
            barrier.wait()
            # Still the same tenant after the other thread has finished work.
            seen[f"{name}_after"] = get_current_restaurant().pk

        threads = [
            threading.Thread(target=worker, args=("alpha", self.alpha)),
            threading.Thread(target=worker, args=("beta", self.beta)),
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=10)

        self.assertEqual(seen["alpha"], self.alpha.pk)
        self.assertEqual(seen["beta"], self.beta.pk)
        self.assertEqual(seen["alpha_after"], self.alpha.pk)
        self.assertEqual(seen["beta_after"], self.beta.pk)

    def test_async_tasks_keep_their_own_tenant(self):
        """Interleaved asyncio tasks (one event loop) do not share state."""

        async def worker(restaurant):
            set_current_restaurant(restaurant)
            await asyncio.sleep(0)
            first = get_current_restaurant().pk
            await asyncio.sleep(0)
            return first, get_current_restaurant().pk

        async def main():
            return await asyncio.gather(worker(self.alpha), worker(self.beta))

        results = asyncio.run(main())
        self.assertEqual(results, [(self.alpha.pk, self.alpha.pk), (self.beta.pk, self.beta.pk)])

    def test_tenant_scope_restores_the_previous_tenant(self):
        set_current_restaurant(self.alpha)
        with tenant_scope(self.beta) as scoped:
            self.assertEqual(scoped, self.beta)
            self.assertEqual(get_current_restaurant(), self.beta)
        self.assertEqual(get_current_restaurant(), self.alpha)

        with tenant_scope(self.beta):
            with tenant_scope(self.alpha):
                self.assertEqual(get_current_restaurant(), self.alpha)
            self.assertEqual(get_current_restaurant(), self.beta)

    def test_unscoped_access_restores_the_previous_bypass(self):
        self.assertFalse(tenancy_bypassed())
        with unscoped_access():
            self.assertTrue(tenancy_bypassed())
            with unscoped_access():
                self.assertTrue(tenancy_bypassed())
            self.assertTrue(tenancy_bypassed())
        self.assertFalse(tenancy_bypassed())

    def test_middleware_clears_the_tenant_after_a_request(self):
        set_current_restaurant(self.beta)
        response = self.client.get("/api/health/")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertIsNone(get_current_restaurant())
        self.assertFalse(in_request())
