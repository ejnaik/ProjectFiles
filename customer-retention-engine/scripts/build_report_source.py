from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.colors import HexColor, Color, white
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph
from reportlab.lib.styles import ParagraphStyle
from pathlib import Path
import json, math

P=Path('docs/Olist_Retention_Engine_Technical_Report.pdf')
for n, f in [('Body','DejaVuSans.ttf'),('Bold','DejaVuSans-Bold.ttf'),('Mono','DejaVuSansMono.ttf')]:
    pdfmetrics.registerFont(TTFont(n,'/usr/share/fonts/truetype/dejavu/'+f))
pdfmetrics.registerFontFamily('Body',normal='Body',bold='Bold')
W,H=A4; M=43; CW=W-2*M
N='#10263B'; HN='#183B51'; TEAL='#0B806E'; MINT='#E2F4EE'; BG='#F7F9FB'; LINE='#D8E3E9'; INK='#1F3040'; MUT='#586B7B'; AMBER='#9A650F'; YEL='#FFF4DB'; RED='#C1534C'; BLUE='#E8F1F8'
c=canvas.Canvas(str(P),pagesize=A4,pageCompression=1)
c.setTitle('Olist Retention Intelligence | Technical Project Report')
c.setAuthor('Ejisaya Naik')
c.setSubject('XGBoost, TreeSHAP, LangChain, FAISS, FastAPI, Streamlit; evaluation and live deployment')
def col(x):return HexColor(x)
def rect(x,y,w,h,fill,stroke=None,r=0):
    c.setFillColor(col(fill));c.setStrokeColor(col(stroke or fill))
    if r:c.roundRect(x,H-y-h,w,h,r,fill=1,stroke=1 if stroke else 0)
    else:c.rect(x,H-y-h,w,h,fill=1,stroke=1 if stroke else 0)
def line(x1,y1,x2,y2,color=LINE,width=0.8):
    c.setStrokeColor(col(color));c.setLineWidth(width);c.line(x1,H-y1,x2,H-y2)
def txt(x,y,s,size=10,font='Body',color=INK):
    c.setFillColor(col(color));c.setFont(font,size);c.drawString(x,H-y-size,s)
def right(x,y,s,size=10,font='Body',color=INK):
    c.setFillColor(col(color));c.setFont(font,size);c.drawRightString(x,H-y-size,s)
def para(x,y,w,s,size=10,leading=None,color=INK,font='Body'):
    sty=ParagraphStyle('p',fontName=font,fontSize=size,leading=leading or size*1.48,textColor=col(color),spaceAfter=0)
    p=Paragraph(s,sty);_,h=p.wrap(w,1000);p.drawOn(c,x,H-y-h);return y+h
def label(x,y,s):txt(x,y,s.upper(),9,'Bold',TEAL)
def section(y,s):txt(M,y,s,15,'Bold',N);return y+26
def page(num,title,sub):
    rect(0,0,W,8,TEAL);txt(M,22,'RETENTION INTELLIGENCE / TECHNICAL PROJECT REPORT',8,'Bold',TEAL)
    right(W-M,22,'29 DEC 2026',8,'Body',MUT)
    txt(M,47,title,22,'Bold',N)
    para(M,81,CW,sub,10.2,14.5,MUT)
    line(M,112,W-M,112)
    return 127

def finish(num):
    line(M,H-43,W-M,H-43)
    txt(M,H-34,'Olist Retention Intelligence | Independent portfolio research',8,'Body',MUT)
    right(W-M,H-34,f'{num:02d} / 08',8,'Bold',TEAL)
    c.showPage()
def callout(y,title,body,fill=MINT,accent=TEAL,h=76):
    rect(M,y,CW,h,fill,r=8);rect(M,y,4,h,accent)
    txt(M+14,y+10,title,11,'Bold',accent)
    end=para(M+14,y+27,CW-28,body,9.6,14,INK)
    assert end < y+h-4,(title,end,y+h)
    return y+h
def bullet(y,head,body):
    rect(M,y+5,5,5,TEAL,r=1)
    return para(M+15,y,CW-15,f'<b>{head}</b> {body}',10.1,15.3)+11
def metric(x,y,w,l,value,sub):
    rect(x,y,w,96,BG,LINE,8);txt(x+12,y+10,l,8.7,'Bold',MUT)
    txt(x+12,y+30,value,23,'Bold',TEAL);para(x+12,y+65,w-24,sub,8.1,11,MUT)
def link(x,y,label,url,w=None):
    txt(x,y,label,10,'Bold',TEAL);c.linkURL(url,(x,H-y-13,x+(w or pdfmetrics.stringWidth(label,'Bold',10)),H-y),relative=0,thickness=0)
def table(y,headers,rows,widths,rowh=31):
    x=M;rect(x,y,CW,30,HN,r=4)
    xx=x
    for i,h in enumerate(headers):
        txt(xx+9,y+7,h,9,'Bold','#FFFFFF');xx+=widths[i]
    y+=30
    for j,row in enumerate(rows):
        fill='#F0F6F8' if j%2==0 else '#FFFFFF';rect(x,y,CW,rowh,fill)
        xx=x
        for i,v in enumerate(row):
            sz=9.6;f='Bold' if i==0 else 'Body';para(xx+9,y+7,widths[i]-17,str(v),sz,12,INK,f);xx+=widths[i]
        line(x,y+rowh,x+CW,y+rowh)
        y+=rowh
    return y
def step(x,y,w,h,title,body,color=BLUE):
    rect(x,y,w,h,color,LINE,7);txt(x+11,y+9,title,10,'Bold',N)
    para(x+11,y+27,w-22,body,8.9,12,MUT)
def arrow(x,y1,y2):
    line(x,y1,x,y2-4,TEAL,1.5);c.setFillColor(col(TEAL))
    p=c.beginPath();p.moveTo(x,H-y2);p.lineTo(x-4,H-y2+6);p.lineTo(x+4,H-y2+6);p.close();c.drawPath(p,fill=1,stroke=0)

m=json.loads(Path('artifacts/demo/metrics.json').read_text())
f=m['full']['metrics'];p=m['pilot']['metrics'];b=f['tabular'];a=m['llm_audit'];llm=m['pilot']['llm'];bm=json.loads(Path('artifacts/demo/benchmark.json').read_text())
pct=lambda v,n=2:f'{v*100:.{n}f}%'
fmt=lambda v:f'{v:,}'
# 1 - Executive summary
rect(0,0,W,252,N);rect(0,0,W,8,TEAL);txt(M,26,'TECHNICAL REPORT   /   INDEPENDENT PORTFOLIO RESEARCH',9,'Bold','#83E2C5')
para(M,55,CW,'Olist Retention<br/>Intelligence',33,40,'#FFFFFF','Bold')
para(M,151,CW,'Temporal XGBoost, genuine customer feedback, multilingual FMs, explainability and a guarded LangChain workflow.',12.2,17.5,'#D9E6EF')
txt(M,211,'Ejisaya Naik  |  December 2026',10,'Body','#D9E6EF')
g=12;mw=(CW-2*g)/3
metric(M,270,mw,'SOURCE ORDERS','99,441','Real Olist transactions')
metric(M+mw+g,270,mw,'EVALUATED COHORT','34,697','Unique customer snapshots')
metric(M+2*(mw+g),270,mw,'LLM PILOT','685','Real written reviews classified')
y=387;y=section(y,'The research question')
y=para(M,y,CW,'Can genuine customer reviews add predictive value beyond transactional and rating features for 90-day purchase inactivity? Can those reviews inform transparent, policy-grounded service recovery?',10.6,16)+17
y=section(y,'What changed from the previous version')
y=bullet(y,'Real data:', 'Replaced the telecom/synthetic-complaint experiment with actual Olist orders and written customer feedback.')
y=bullet(y,'Temporal experiments:', 'Compared behavioral XGBoost, TF-IDF, multilingual E5 embeddings and local Qwen issue extraction with label maturation gaps and paired bootstraps.')
y=bullet(y,'Decision support:', 'FastAPI and Streamlit, native TreeSHAP, LangChain LCEL, FAISS policy retrieval and explicit human approval.')
y=callout(y,'Key finding','In the full test cohort 99.10% were inactive; tabular ROC-AUC was 0.534 and lift at the top 20% was 1.003x. No reliable text-feature uplift was demonstrated. This is a research prototype, not a production targeting system.',YEL,AMBER,88)
link(M,y+15,'GitHub repository','https://github.com/ejnaik/ProjectFiles/tree/main/customer-retention-engine')
link(M+190,y+15,'Hosted demonstration','https://customer-retention-engine-zxdz.onrender.com')
finish(1)

# 2 - Data and leakage safe design
y=page(2,'Real data and temporal cohorts','Olist Brazilian E-Commerce Public Dataset, official Kaggle v2; historical anonymized commercial data (2016-2018).')
y=section(y,'Source coverage')
data=m['cohort']['source_counts']
w=(CW-20)/3
for j,(l,val,msg) in enumerate([('Orders',fmt(data['orders']),'Placed order events'),('Unique people',fmt(data['unique_customers']),'Persistent anonymized IDs'),('Written reviews',fmt(data['written_reviews']),'Title or comment present')]):
    metric(M+j*(w+10),y,w,l.upper(),val,msg)
y+=111
y=section(y,'Point-in-time feature availability')
step(M,y,CW,62,'First observed order → 30-day history','Order-specific customer_id joins to customer_unique_id. Build one snapshot per person. Aggregate orders, payments, items and ratings.',BLUE);y+=72
step(M,y,CW,62,'Cutoff → future 90-day label','Review answer and realized delivery times must be <= cutoff. Inactivity = no recorded placed order during (cutoff, cutoff + 90 days].',MINT);y+=73
y=section(y,'Chronologically separated folds')
y=table(y,['Fold / cutoff dates','Customers','Repeat','Written text'],[
('Train: Oct 2016–Sep 2017','22,643','223','8,729'),('Validation: Jan 2018','5,298','45','1,824'),('Test: May 2–31, 2018','6,756','61','2,720'),('Total selected','34,697','329','13,273')],[238,90,78,CW-406],31)
y+=14
y=para(M,y,CW,'Training labels mature by 29 Dec 2017, validation labels by 1 May 2018, and test labels by 29 Aug 2018. The observed window ends 31 Aug 2018; intervening dates are intentionally excluded. Transactional amount and item fields are assumed recorded at purchase because individual payment/item timestamps are absent.',9.6,14,MUT)+15
callout(y,'Definition and scope','Non-contractual inactivity is not confirmed churn. A customer may return later, purchase elsewhere, or never have intended repeat purchases. Actual cancellation, contact consent and treatment outcomes are unavailable.',YEL,AMBER,76)
finish(2)

# 3 - Model pipeline
y=page(3,'Four feature representations','Use the same XGBoost training settings and chronology per comparison; fit statistical transformations on training data only.')
y=section(y,'28 behavioral and rating predictors')
y=para(M,y,CW,'Order frequency, recency, payment amount, installments, items, category diversity, freight, delivery latency, overdue orders, review counts, review rating, feedback availability and review recency. Exclude original identifiers and demographics.',10,15)+16
for title,body,color in [
 ('A. Tabular baseline','Numeric features only; XGBoost native missing values. Learn rare repeat event and invert the score to get inactivity risk.',MINT),
 ('B. TF-IDF + SVD','Character 3-5 grams, 12,000 vocabulary limit, minimum document frequency 3. Train-only 32-dimensional truncated SVD.',BLUE),
 ('C. Multilingual encoder (E5/PCA)','Real quantized multilingual E5-small (XLM-R-family) embeddings: 384 dimensions, normalized mean pooling, <=80 tokens. Train-only 32-dimensional PCA.',BLUE),
 ('D. LLM structured issue (pilot)','Local Qwen2.5-0.5B-Instruct Q4_K_M; target-blind Portuguese review prompt, constrained named-category generation, Pydantic validation and eight one-hot flags.',YEL)]:
    step(M,y,CW,76,title,body,color);y+=87
y=section(y,'XGBoost training')
y=para(M,y,CW,'Binary logistic repeat-event objective; base score initialized to training prevalence; maximum 250 trees, depth 3, eta 0.045, subsample/colsample 0.85, min child weight 2, lambda 4, seed 42. Validation repeat AUPRC early stopping (30 rounds). Saved boosters sliced to the selected number of trees.',9.8,14.4)+14
callout(y,'Fair comparisons','Full cohort: A/B/C, same 6,756 test customers. Review-only pilot: A/B/C/D on the same 259 weighted test rows. No cost or model uplift is manufactured.',MINT,TEAL,68)
finish(3)

#4 - metric
y=page(4,'Recall@Top-20% explained','Recall under fixed contact capacity is a ranking metric, not a reduction in churn or an intervention effect.')
txt(M,y,'Illustration: 100 customers, 30 inactive',15,'Bold',N);y+=24
y=para(M,y,CW,'Sort by predicted inactivity. Select the highest-risk 20 customers. Assume 18 of those 20 are actually inactive.',10,14.5)+13
cell=19;gap=5;left=M+6
for i in range(100):
    xx=left+(i%20)*(cell+gap); yy=y+(i//20)*(cell+gap)
    fill=TEAL if i<18 else '#A9BAC5' if i<20 else '#D79E42' if i<32 else '#DEE6EB'
    rect(xx,yy,cell,cell,fill,r=3)
c.setStrokeColor(col(TEAL));c.setLineWidth(1.3);c.roundRect(left-4,H-y-cell-4,20*(cell+gap)-gap+8,cell+8,5,fill=0,stroke=1)
y+=124
for dx,fill,t in [(0,TEAL,'18 captured inactive'),(174,'#D79E42','12 missed inactive'),(347,'#DEE6EB','Other customers')]:
    rect(M+dx,y+1,9,9,fill,r=2);txt(M+dx+14,y-2,t,8.2,'Body',MUT)
y+=26;rect(M,y,CW,44,MINT,r=7);txt(M+12,y+9,'Recall@20% = 18 / 30 = 60%',16,'Bold',TEAL);y+=58
y=section(y,'Actual full holdout: tabular baseline')
y=table(y,['Ranking group','Inactive','Repeat','Total'],[('Selected top 20%','1,344','8','1,352'),('Remaining ~80%','5,351','53','5,404'),('Total','6,695','61','6,756')],[204,100,100,CW-404],29);y+=15
for label_,formula,defn in [
('Recall@20%','1,344 / 6,695 = 20.07%','Fraction of all inactive customers identified.'),
('Precision@20%','1,344 / 1,352 = 99.41%','Fraction of selected customers who are inactive.'),
('Lift@20%','99.41% / 99.10% = 1.003x','Relative to the underlying inactivity prevalence.')]:
    txt(M,y,label_,10,'Bold',N);right(W-M,y,formula,10,'Bold',TEAL);para(M,y+15,CW,defn,9,12,MUT);y+=40
callout(y,'The class imbalance trap','99.41% precision sounds excellent, but almost everyone in the holdout is inactive. Random ranking captures about 20% of inactive customers, so 20.07% recall and lift near 1 indicate little business targeting value.',YEL,AMBER,82)
finish(4)

# 5 - full benchmark
y=page(5,'Full cohort — measured results','6,756 test customers; 61 repeat purchases; 6,695 inactive. Same folds, model family and budget across the three variants.')
rows=[]
for name,k in [('Tabular XGBoost','tabular'),('Tabular + TF-IDF','tfidf'),('Tabular + E5','bert')]:
    v=f[k];rows.append((name,f'{v["roc_auc"]:.4f}',pct(v['pr_auc_repeat'],3),pct(v['recall_top20']),f'{v["lift_top20"]:.3f}x'))
y=table(y,['Variant','ROC-AUC','Repeat AP','Recall@20%','Lift@20%'],rows,[167,88,91,93,CW-439],32);y+=20
y=section(y,'Repeat-order average precision')
vals=[('Random ranking',1-b['prevalence'],'#A9BAC5'),('Tabular',b['pr_auc_repeat'],TEAL),('TF-IDF',f['tfidf']['pr_auc_repeat'],'#5085A2'),('E5/PCA',f['bert']['pr_auc_repeat'],'#5085A2')]
maxv=.013;start=M+134;barw=CW-204
for title,v,fill in vals:
    txt(M,y+4,title,9.7,'Bold',N);rect(start,y,barw,19,'#E5EDF1',r=3);rect(start,y,barw*v/maxv,19,fill,r=3);right(W-M,y+3,pct(v,3),10,'Bold',N);y+=31
y=para(M,y,CW,'AP (average precision) for the rare repeat-purchase event is more revealing than majority-class accuracy. A random ranking has AP equal to repeat prevalence. The constant training-prevalence baseline has Brier 0.008948, essentially the same as the trained models.',9.6,14,MUT)+18
y=section(y,'Paired bootstrap: repeat AP difference')
rows=[]
for name,k in [('TF-IDF minus tabular','tfidf'),('E5 minus tabular','bert')]:
    v=m['full']['comparison'][k]
    rows.append((name,f'{v["difference"]*100:+.4f} pp',f'{v["ci95"][0]*100:+.3f} to {v["ci95"][1]*100:+.3f} pp'))
y=table(y,['Comparison','Delta AP','95% interval'],rows,[236,113,CW-349],34);y+=15
y=para(M,y,CW,'300 paired, class-stratified resamples of the same test customers. Both intervals include zero. Uncertainty is conditional on observed class composition; no claim of statistically reliable lift.',9.6,14,MUT)+18
callout(y,'Conclusion','Keep the tabular model as the simplest reference for the public demo. These models do not yet support a reliable production intervention strategy. Improved data and a more appropriate business target are needed before deployment at an actual retailer.',YEL,AMBER,86)
finish(5)

#6 - pilot, audit
y=page(6,'Real LLM pilot and quality audit','685 target-blind local Qwen generations from actual Portuguese written reviews; 100% valid category outputs, not 100% semantic accuracy.')
y=section(y,'Weighted matched comparison')
y=para(M,y,CW,'Review-bearing pilot: 326 train, 100 validation, 259 test (29 repeaters). Retain all rare repeaters; randomly sample inactive reviewers; fit/evaluate with inverse inclusion weights. Weighted test population 2,720, repeat rate 1.066%.',9.7,14)+11
rows=[]
for name,k in [('Tabular','tabular'),('TF-IDF','tfidf'),('E5/PCA','bert'),('Qwen issue','llm')]:
    v=p[k];rows.append((name,f'{v["roc_auc"]:.4f}',pct(v['pr_auc_repeat'],3),pct(v['recall_top20']),f'{v["lift_top20"]:.3f}x'))
y=table(y,['Variant','ROC-AUC','Repeat AP','Recall@20%','Lift@20%'],rows,[167,88,91,93,CW-439],28);y+=11
v=m['pilot']['comparison']['llm']
y=para(M,y,CW,f'Qwen minus baseline repeat AP: <b>{v["difference"]*100:+.4f} pp</b>; 95% paired stratified bootstrap interval [{v["ci95"][0]*100:+.3f}, {v["ci95"][1]*100:+.3f}] pp (300 draws). The matched pilot does not demonstrate reliable benefit.',9.5,13.7)+14
y=section(y,'What the local LLM actually extracted')
for title,k in [('Positive','positive'),('Delivery','delivery'),('Quality','quality'),('Wrong/missing','wrong_or_missing_item'),('Service/refund','service_or_refund'),('Other negative','other_negative'),('Neutral/mixed','neutral_or_mixed'),('Unclear','unclear')]:
    val=llm['counts_by_issue'][k]
    txt(M,y,title,8.7,'Body',N);rect(M+122,y+1,CW-174,10,'#E5EDF1',r=2)
    if val:rect(M+122,y+1,(CW-174)*val/420,10,TEAL if k=='positive' else '#5085A2',r=2)
    right(W-M,y,str(val),8.9,'Bold',N);y+=17
y+=8
y=section(y,'40-review semantic diagnostic')
y=table(y,['Metric','Qwen','Rating <=3 rule'],[('Exact issue category accuracy','40.0%','Not applicable'),('Actionable complaint precision','100.0%','83.3%'),('Actionable complaint recall','66.7%','83.3%'),('Actionable complaint F1','0.800','0.833')],[250,115,CW-365],25);y+=10
y=para(M,y,CW,'Single assistant annotations, rating-stratified and nonrepresentative; no independent human gold labels. The LLM missed complaints and often confused issue types. Categories must be treated as uncertain hypotheses.',9.2,13,MUT)
finish(6)

#7 - workflow
y=page(7,'Explainability and retention workflow','Live score and native TreeSHAP, precomputed text features, LangChain LCEL and illustrative policy retrieval.')
for title,body,fill in [
 ('1  SCORE + EXPLAIN','XGBoost predicts repeat ordering; invert score and native TreeSHAP log-odds contributions for inactivity. Group latent text components.',MINT),
 ('2  ROUTE CASE','Use historical issue hypothesis, delivery evidence and review rating. Raw high inactivity scores alone are not sufficient for outreach.',BLUE),
 ('3  RETRIEVE POLICY','FAISS cosine similarity over seven example policy descriptions, then explicit issue eligibility filtering.',BLUE),
 ('4  DRAFT + VALIDATE','Canonical advisory template, deterministic consent guard and human approval. Private optional ChatOpenAI draft is unverified.',MINT)]:
    step(M,y,CW,63,title,body,fill);y+=66
    if title[0]!='4':arrow(W/2,y+1,y+10);y+=13
y+=6
y=section(y,'Historical case demonstration')
cases=json.loads(Path('artifacts/demo/cases.json').read_text())
case=next(x for x in cases if x.get('review_issue')=='delivery')
score=case['models']['full_tabular']['expected_inactivity']
rect(M,y,CW,119,BG,LINE,8)
txt(M+12,y+10,f'{case["id"]}  |  Snapshot {case["cutoff"]}',11,'Bold',N)
txt(M+12,y+31,pct(score),24,'Bold',TEAL)
txt(M+152,y+38,'Estimated inactivity (research only)',10,'Body',MUT)
para(M+12,y+65,CW-24,f'Review issue suggested by Qwen: delivery. Historical observed review score: {case["review_score"]:.1f}/5. Suggested P01: investigate delivery and verify tracking. No compensation or outreach approved.',9.5,14,INK)
y+=130
callout(y,'Privacy and safeguards','The deployed interface exposes only anonymous case labels and derived features, not original customer IDs or verbatim feedback. Consent is unknown; no outreach, discounts, refunds or other actions are executed. All issue hypotheses and policy suggestions require human confirmation.',YEL,AMBER,93)
finish(7)

# 8 - deployment/repro
y=page(8,'Reproduction and next steps','Free-plan portfolio application, benchmark evidence and transparent research limitations.')
y=section(y,'Public application and source')
link(M,y,'GitHub — ProjectFiles/customer-retention-engine','https://github.com/ejnaik/ProjectFiles/tree/main/customer-retention-engine');y+=19
link(M,y,'Render — Olist Retention Lab','https://customer-retention-engine-zxdz.onrender.com');y+=19
link(M,y,'FastAPI interactive documentation','https://customer-retention-engine-zxdz.onrender.com/docs');y+=29
y=section(y,'Local reproducibility')
rect(M,y,CW,113,N,r=7)
cmds=['python -m pip install -r requirements.txt','python scripts/download_data.py --dest data/raw','python scripts/download_models.py --dest models','python -m retention.snapshots --raw data/raw --out artifacts/local','python -m uvicorn retention.api:app --port 8000']
for i,cmd in enumerate(cmds):txt(M+10,y+9+i*20,cmd,8.0,'Mono','#E6F0F4')
y+=124
y=para(M,y,CW,'README documents the full encoder and Qwen inference, four-way training, artifact export, tests, CPU model server and local Streamlit commands. Raw data and foundation-model weights are downloaded privately and checksum verified; not bundled.',9.6,14)+11
y=bullet(y,'Validation:', '15 automated checks passed for model artifact reload, arithmetic, SHAP additivity, label maturity, API, audit counts and hard policy guards.')
y=bullet(y,'Measured CPU time:', f'13,273 E5 embeddings: 150.58 s; 685 real Qwen generations: 116.2 s. Warm hosted-style local scoring + SHAP + deterministic plan median {bm["median_ms"]:.2f} ms; p90 {bm["p90_ms"]:.2f} ms (36 calls). Not analyst triage-time savings.')
y=section(y,'Production evidence required')
y=bullet(y,'Better outcome:', 'Acquire a truly longitudinal repeat/subscription dataset and validated cancellation or purchase labels.')
y=bullet(y,'Language evaluation:', 'Use independent expert complaint annotations, stronger multilingual models, calibrated uncertainty and human fallback.')
y=bullet(y,'Experiment:', 'Randomize approved interventions and measure incremental retention, costs, consent and policy errors; avoid causal inference from SHAP.')
y+=2
line(M,y,W-M,y);y+=10
txt(M,y,'Data and model attribution',9,'Bold',N);y+=16
link(M,y,'Olist official dataset — CC BY-NC-SA 4.0','https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce');y+=17
link(M,y,'Multilingual E5 encoder','https://huggingface.co/Xenova/multilingual-e5-small');link(M+240,y,'Qwen GGUF model','https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF');y+=14
finish(8)
c.save()
print(P,P.stat().st_size)
