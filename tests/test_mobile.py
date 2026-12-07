import unittest
from moj_tauron.mobile import available_targets, selected_targets, panel_enabled, mobile_payload, deliver

class RoutingTests(unittest.TestCase):
    def test_existing_defaults(self):
        self.assertTrue(panel_enabled({}))
        self.assertEqual(selected_targets({}), [])
        self.assertEqual(selected_targets({"mobile_targets":["mobile_app_phone"]}), [])
    def test_only_selected_valid_targets(self):
        self.assertEqual(selected_targets({"notify_mobile":True,"mobile_targets":
            ["mobile_app_b","mobile_app_a","mobile_app_b","notify_everyone","mobile_app_../bad"]}),
            ["mobile_app_a","mobile_app_b"])
        self.assertEqual(available_targets({"mobile_app_a":0,"notify":0,"mobile_app_":0}),["mobile_app_a"])
    def test_tag_isolated_by_kind_and_entry(self):
        a=mobile_payload("a","payment","Title","Message")
        b=mobile_payload("a","payment","","",clear=True)
        self.assertEqual(a["data"]["tag"],b["data"]["tag"])
        self.assertEqual(b["message"],"clear_notification")
        self.assertNotEqual(a["data"]["tag"],mobile_payload("b","payment","T","M")["data"]["tag"])
        self.assertNotEqual(a["data"]["tag"],mobile_payload("a","new","T","M")["data"]["tag"])
        with self.assertRaises(ValueError):
            mobile_payload("a","new","","",clear=True)
    def test_panel_can_be_disabled(self):
        self.assertFalse(panel_enabled({"notify_panel":False}))

class DeliveryTests(unittest.IsolatedAsyncioTestCase):
    async def test_only_available_selected_and_isolated_failures(self):
        calls=[]
        async def call(domain, target, payload, blocking):
            calls.append((domain,target,payload,blocking))
            if target == "mobile_app_b":
                raise RuntimeError("fake")
        payload=mobile_payload("a","test","Title","Test")
        ok,fail=await deliver(call,["mobile_app_a","mobile_app_b","mobile_app_missing"],
              ["mobile_app_a","mobile_app_b","mobile_app_unselected"],payload)
        self.assertEqual(ok,["mobile_app_a"])
        self.assertEqual(fail,["mobile_app_b","mobile_app_missing"])
        self.assertEqual({x[1] for x in calls},{"mobile_app_a","mobile_app_b"})
    async def test_no_targets(self):
        async def call(*args,**kwargs):
            self.fail("unexpected send")
        self.assertEqual(await deliver(call,[],["mobile_app_a"],{}),([],[]))
