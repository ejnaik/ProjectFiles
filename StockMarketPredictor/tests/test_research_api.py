import json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage,AIMessageChunk
import research_uploads as u
from main import app
class FakeResearchLLM:
    def __init__(self,*args,**kwargs):self.i=0
    def bind_tools(self,tools):return self
    def invoke(self,messages):
        self.i+=1
        if self.i==1:return AIMessage(content="",tool_calls=[{"name":"market_history","args":{"ticker":"AAPL","years":1},"id":"test"}])
        return AIMessage(content="ready")
    def stream(self,messages):yield AIMessageChunk(content="The fixture observation [S1] is retrospective.")
class TestResearchAPI(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.p=patch.object(u,"DATA_ROOT",Path(self.tmp.name));self.p.start();self.client=TestClient(app)
        self.token=self.client.post("/research/workspaces").json()["token"];self.h={"X-Research-Workspace":self.token}
    def tearDown(self):self.p.stop();self.tmp.cleanup()
    def upload(self):
        r=self.client.post("/research/files",headers=self.h,files={"file":("income.csv",b"firm,revenue\nA,10\nB,20\n","text/csv")});self.assertEqual(r.status_code,201);return r.json()
    def test_file_routes_and_calculation(self):
        f=self.upload();r=self.client.post("/research/table",headers=self.h,json={"upload_ids":[f["id"]],"table_id":f["tables"][0]["id"],"operation":"sum","column":"revenue"});self.assertEqual(r.status_code,200);self.assertEqual(r.json()["value"],30)
        other=self.client.post("/research/workspaces").json()["token"];self.assertEqual(self.client.get("/research/files",headers={"X-Research-Workspace":other}).json(),[])
        self.assertEqual(self.client.delete("/research/files/"+f["id"],headers=self.h).status_code,200)
        self.assertEqual(self.client.get("/research/files",headers=self.h).json(),[])
    def test_private_no_remote_consent(self):
        f=self.upload()
        with patch("research_agent.ChatOpenAI",side_effect=AssertionError("LLM must not be instantiated")):
            r=self.client.post("/chat/stream",json={"ticker":"AAPL","research_mode":"multi","message":"Summarize my spreadsheet","workspace_token":self.token,"upload_ids":[f["id"]],"allow_upload_llm":False})
        events=[json.loads(x) for x in r.text.splitlines()];self.assertTrue(events[-1]["evidence"][0]["private"]);self.assertIn("processed locally",events[-1]["text"])
    def test_provider_tool_stream(self):
        mock={"ticker":"AAPL","source":"fixture","url":"https://example.com","last_date":"2025-01-01","period_return_pct":2}
        with patch.dict(os.environ,{"FININTEL_LLM":"1","OPENAI_API_KEY":"TEST_ONLY"}),patch("research_agent.ChatOpenAI",FakeResearchLLM),patch("research_sources.market",return_value=mock):
            r=self.client.post("/chat/stream",json={"ticker":"AAPL","research_mode":"multi","message":"AAPL one year performance"})
        events=[json.loads(x) for x in r.text.splitlines()];self.assertEqual(events[-1]["tool_calls"],1);self.assertIn("[S1]",events[-1]["text"]);self.assertTrue(any(x["type"]=="delta" for x in events))
    def test_routes(self):
        self.assertEqual(self.client.get("/research/providers").status_code,200);self.assertIn("Multi-source",self.client.get("/chat").text);self.assertEqual(self.client.get("/static/sample_financial_panel.csv").status_code,200)
if __name__=="__main__":unittest.main()
