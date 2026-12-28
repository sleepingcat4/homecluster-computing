import tempfile,unittest
from pathlib import Path
from unittest.mock import Mock
import requests
from bot import Bot
from cluster import Store,Join
from notice import NOTICE,VERSION
class Tests(unittest.TestCase):
 def test_notice_precedes_link_and_withdraw_revokes_it(self):
  with tempfile.TemporaryDirectory() as d:
   bot=object.__new__(Bot);bot.store=Store(Path(d)/'state.sqlite3');bot.send=Mock();bot.call=Mock();bot.url='https://compute.sleeping-ai.com/'
   bot.handle({'message':{'chat':{'type':'private','id':42},'text':'/start'}});self.assertIn(NOTICE,bot.send.call_args.args[1]);self.assertEqual(bot.store.stats()['online_devices'],0)
   bot.handle({'callback_query':{'id':'test','from':{'id':42},'message':{'chat':{'id':42,'type':'private'}},'data':'agree:'+VERSION}})
   link=bot.send.call_args.kwargs['reply_markup']['inline_keyboard'][0][0]['url'];grant=link.split('#join=')[1]
   session=bot.store.join(Join(consent_version=VERSION,accept_notice=True,authorised_device=True,grant=grant))
   bot.handle({'message':{'chat':{'type':'private','id':42},'text':'/withdraw'}})
   self.assertEqual(bot.store.stats()['online_devices'],0)
 def test_transport_error_never_exposes_bot_token(self):
  bot=object.__new__(Bot);bot.token='test-not-a-real-token';bot.session=Mock();bot.session.post.side_effect=requests.HTTPError('URL containing test-not-a-real-token')
  with self.assertRaises(RuntimeError) as caught:bot.call('getMe')
  self.assertNotIn(bot.token,str(caught.exception))
