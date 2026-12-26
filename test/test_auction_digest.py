import unittest
from unittest.mock import patch

from src.notification.daily_digest import send_auction_digest


class AuctionMailTest(unittest.TestCase):
    def test_mime_and_partial_refusal(self):
        sel=dict(scan_date='2026-12-25',strategy='weak_to_strong',source='auction_live',
                 version='竞价 v3',stocks=[],note='量比 ≥1.5 倍 0',generated_at='2026-12-25 09:25:12')
        cfg=dict(email='test@example.org',password='mock',smtp_server='example.org',smtp_port=587,
                 to_email=['one@example.org','two@example.org'])
        with patch('src.notification.daily_digest.EMAIL_CONFIG',cfg),patch('smtplib.SMTP') as smtp:
            send=smtp.return_value.send_message
            send.return_value={}
            self.assertTrue(send_auction_digest(sel))
            msg=send.call_args.args[0]
            self.assertEqual(msg['To'],', '.join(cfg['to_email']))
            self.assertIn('0 只',msg['Subject'])
            self.assertIn('没有股票满足',msg.get_payload()[0].get_payload(decode=True).decode())
            sel['stocks']=[dict(rank=1,code='600001',name='<样本>',price=10,score=99,
                            values=dict(quote_time='20261225092503',open_up_pct=1.05,
                                        vol_ratio=1.52,volume_source='盘前快照'))]
            send.return_value={'two@example.org':(550,b'refused')}
            self.assertFalse(send_auction_digest(sel))
            html=send.call_args.args[0].get_payload()[0].get_payload(decode=True).decode()
            for token in ('&lt;样本&gt;','09:25:03','1.52 倍','盘前快照','history/2026-12-25'):
                self.assertIn(token,html)
            sel['source']='daily'
            with self.assertRaises(ValueError):
                send_auction_digest(sel)
            self.assertEqual(send.call_count,2)
