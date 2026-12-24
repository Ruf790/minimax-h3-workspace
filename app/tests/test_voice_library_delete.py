"""Verify existing takes-delete API on disposable files only (no audio generation)."""
import sys,tempfile,json,unittest
from types import SimpleNamespace
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parents[1]))
import voicelab
from aiohttp import web
class VoiceLibraryDelete(unittest.IsolatedAsyncioTestCase):
 async def test_only_selected_fixture_removed(self):
  with tempfile.TemporaryDirectory(prefix='Workspace voice fixture ') as tmp:
   s=voicelab.Store(tmp);a=s.add_take(b'fixture a','.wav',{});b=s.add_take(b'fixture b','.wav',{});saved=s.vdir/'sample.wav';saved.write_bytes(b'saved fixture')
   result=await s.h_take_delete(SimpleNamespace(match_info={'id':a['id']}));self.assertTrue(json.loads(result.text)['ok']);self.assertFalse((s.odir/a['id']).exists());self.assertTrue((s.odir/b['id']).exists());self.assertTrue(saved.exists())
   reopened=voicelab.Store(tmp);self.assertEqual([x['id'] for x in json.loads((await reopened.h_takes(None)).text)],[b['id']])
   with self.assertRaises(web.HTTPNotFound):await reopened.h_take_delete(SimpleNamespace(match_info={'id':'nonexistent.wav'}))
if __name__=='__main__':unittest.main()
