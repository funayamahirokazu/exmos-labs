import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import llm_adapter as la
import orchestrator as orch

class TestLlmAdapter(unittest.TestCase):
    def test_fallback_without_key(self):
        os.environ.pop("GEMINI_API_KEY", None)
        self.assertEqual(la.generate("テスト", "public")["provider"], "local-fallback")
    def test_confidential_refused(self):
        with self.assertRaises(la.Refused):
            la.generate("秘密", "confidential")
        with self.assertRaises(la.Refused):
            la.generate("個人情報", "personal")
    def test_mock_transport(self):
        mock = lambda p: {"candidates": [{"content": {"parts": [{"text": "応答"}]}}]}
        self.assertEqual(la.generate("hi", "public", transport=mock)["text"], "応答")

class TestCriticVerify(unittest.TestCase):
    def test_verify_requires_artifact_source_confidence(self):
        ok, checks = orch.critic_verify("rnd", {"ok": True, "artifact": __file__,
                                                 "source": "test", "confidence": 0.9})
        self.assertTrue(ok)
        ok, _ = orch.critic_verify("rnd", {"ok": True, "artifact": "/nonexistent",
                                           "source": "", "confidence": None})
        self.assertFalse(ok)

if __name__ == "__main__":
    unittest.main()
