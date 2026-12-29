import unittest
from hybrid_agent.context_limits import select_history, estimate_tokens


class HistoryTests(unittest.TestCase):
    def test_whole_turns_and_order(self):
        pairs = [(f"问题{i}", "回复") for i in reversed(range(12))]
        history, count = select_history(pairs, "问", "", 10000, 0, "full")
        self.assertEqual(count, 12)
        self.assertLess(history.index("问题0"), history.index("问题11"))
        self.assertEqual(select_history(pairs,"问","附件"*100,100,0,"full")[1], 12)
        self.assertEqual(select_history(pairs,"问","",10000,8,"full")[1], 12)

    def test_modes(self):
        pairs = [("问题", "回答"*20)]*100
        sizes = []
        for policy in ("off","compact","balanced","full"):
            history, count = select_history(pairs,"问","附",1000,0,policy)
            self.assertEqual(history.count("用户："),count)
            sizes.append(count)
        self.assertEqual(sizes,[0,1,5,100])
        self.assertTrue(all(a<b for a,b in zip(sizes,sizes[1:])))
