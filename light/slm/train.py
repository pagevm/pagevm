"""Train the PageVM command language model. No network, external data or test examples.
A conditional recurrent language model: subword context + previous symbol + memory -> next DSL token.
Run with OPENBLAS_NUM_THREADS=1 python3 light/slm/train.py under numpy and onnx.
"""
from pathlib import Path
from collections import Counter
import json, hashlib, re, unicodedata, os
import numpy as np
from onnx import helper as h, TensorProto as T, numpy_helper as nh, checker
DEST=Path(__file__).resolve().parents[2]/'local'
SEED=271204
rng=np.random.default_rng(SEED)
def items(s):return s.split('|')
pol=items('zrób|stwórz|przygotuj|zapisz|wygeneruj|wyeksportuj|pokaż|poproszę o|daj mi|utwórz|chcę|potrzebuję|zbuduj|sporządź|wypisz|przedstaw|opracuj|wystaw|przygotować|zapisz mi|proszę przygotować')
eng=items('make|prepare|create|generate|save|export|produce|please give me|show|create a|build|I need|give me|export a|save as')
ctx=items('wydatków|moich kosztów|z tych danych|z arkusza|dla budżetu|tego projektu|z podanych kwot|na podstawie danych|z pozycjami|z bieżących wierszy|dla wydatków|z tego CSV')
ctxen=items('for my budget|of expenses|for this project|from the data|using these rows|with totals|of costs|for all items|from this csv')
writer=items('dokument|dokument tekstowy|zestawienie|zestawienie wydatków|notatkę|notatka|sprawozdanie|opis kosztów|raport tekstowy|raport do druku|raport w Writerze|dokument we Writerze|dokument Writer|podsumowanie tekstowe|listę w Writer|plik tekstowy|podsumowanie w dokumencie|opis w edytorze tekstu|tekst w Writerze|raport')
writeren=items('document|writer document|written summary|text report|text document|note|document in writer|expense summary|short memo|writer report|report')
sheet=items('arkusz|arkusz kalkulacyjny|skoroszyt|tabelę|tabelkę|tabela|zestawienie w Calc|arkusz z sumą|plik Calc|arkusz Calc|arkusz z formułą|tabelę kosztów|dane w arkuszu|dane w Calc|tabelę w Calcu|arkusz z podsumowaniem')
sheeten=items('spreadsheet|sheet|table|worksheet|workbook|calc spreadsheet|budget sheet|table with totals|sheet in calc|calc workbook')
plain={
'WRITER ODT':(writer, writeren),
'CALC ODS':(sheet,sheeten),
'AUDIT OCR':(items('audyt|kontrolę OCR|odczyt ze zrzutu ekranu|kontrolę obrazu|sprawdzenie wizualne|weryfikację OCR|audyt ekranu|test optyczny|porównanie kwoty z obrazem|kontrolę wzrokową|audyt wizualny|weryfikację na ekranie'),items('audit|OCR check|screen check|visual verification|visual audit|screen audit|optical check|image verification')),
'REPORT PACK':(items('pełny raport|pełne zestawienie|raport kompletny|raport ze wszystkim|komplet dokumentów z audytem|cały raport|raport całościowy|raport z OCR|raport wieloaplikacyjny|kompletny raport|pakiet raportowy|pełen raport|wszystkie pliki|paczkę raportu'),items('full report|complete report|report bundle|full package|report pack|all files|full workflow|whole report|report with audit')),
'TOTAL SHOW':(items('sumę|kwotę łączną|sumę kwot|sumę wydatków|łączną wartość|łączny koszt|sumę kosztów|całkowitą kwotę|tylko sumę|łączną kwotę|wynik dodawania|wartość razem|samo podsumowanie liczbowe'),items('total|sum|total amount|total cost|grand total|sum of expenses|combined value|total expenses|total only'))}
extra={
'TOTAL SHOW':'policz|policz koszty|dodaj kwoty|zsumuj liczby|zsumuj pozycje|podlicz mi wydatki|oblicz sumę|podaj sumę|podaj wynik|jaki jest wynik|podlicz wszystko|ile razem|ile to wynosi|ile wynosi suma|ile wydałem|ile wydaliśmy|ile wyszło|ile w sumie|ile kosztuje całość|policz łączną kwotę|oblicz koszty|podsumuj kwoty|jaka jest suma|suma|przelicz wydatki|calculate the sum|add these numbers|sum the amounts|how much in total|what is the total|total the costs|sum up|add up the costs',
'AUDIT OCR':'sprawdź sumę przez OCR|porównaj cyfry na ekranie|odczytaj kwotę z ekranu|sprawdź odczyt na obrazie|zweryfikuj kwotę na ekranie|sprawdź ekran|odczytaj wynik przez OCR|kontroluj sumę optycznie|sprawdź czy suma zgadza się z obrazem|skontroluj obraz|porównaj wynik wizualnie|check the amount with OCR|read the screen|verify the displayed amount|read digits in the screenshot|compare screenshot to total|check screen total',
'CALC ODS':'otwórz Calc z danymi|wstaw do arkusza|wpisz dane do Calc|przenieś do tabeli|przenieś do Calca|tabelka w arkuszu|calc|wpisz do arkusza|put these rows in calc|open in calc',
'WRITER ODT':'napisz raport|napisz notatkę|utwórz notatkę w Writer|writer|wpisz do dokumentu|wygeneruj pismo|wydrukuj raport tekstowy|opisz wydatki|write a report|write a note|write in writer',
'REPORT PACK':'uruchom raport|wykonaj cały proces|przejdź wszystkie etapy|uruchom wszystko|wykonaj pełny raport|przygotuj wszystkie dokumenty i kontrolę OCR|run full report|run everything|run the report',
'STOP':'co jest dzisiaj|jaka pogoda|podaj przepis|opowiedz dowcip|graj muzykę|wyślij plik|wyślij mailem|zmień hasło|prześlij do chmury|usuń wszystko|skasuj dokument|pomnóż wszystkie liczby|kup coś|przetłumacz dokument|oblicz średnią|podaj medianę|wykonaj przelew|anuluj|utwórz wykres|drukuj|otwórz stronę|zaloguj mnie|otwórz program|nie rób nic|jak tam|abc|test|proszę|przygotuj|zrób coś|pokaż dane|chcę plik|połącz konto|rozpakuj plik|pokaż wydatki|dane projektu|uruchom terminal|what is the weather|search web|hello|upload a file|delete all files|cancel|translate|send by email|play music|execute a command|open a website|make a chart|compute average|export|unknown|stop|no|tell me a joke'}
formats={'ODT':'odt|jako odt|w formacie odt|as odt|do odt','ODS':'ods|jako ods|w formacie ods|as ods|do ods','PDF':'pdf|w pdf|w formacie pdf|do pdf|jako pdf|as pdf|to pdf|in pdf|as a pdf','XLSX':'xlsx|w xlsx|w formacie xlsx|do xlsx|jako xlsx|do excela|excel|w Excelu|as xlsx|as an excel file|to excel','DOCX':'docx|do docx|w formacie docx|jako docx|w docx|do Worda|Word|w Wordzie|to Word|as docx|as a Word file'}
def pick(a):return a[rng.integers(len(a))]
def corpus():
    out={}
    def add(s,y):
        if s.strip():out[s.strip()]=y
    for target,(pl,en) in plain.items():
        for i in range(600):
            alt=rng.random()<.30
            v=pick(eng if alt else pol)
            suffix=pick(ctxen if alt else ctx) if rng.random()<.45 else ''
            noun=pick(en if alt else pl)
            add(' '.join([v,noun,suffix]),target)
            add(noun,target)
    for target,phrases in extra.items():
        for a in items(phrases):
            add(a,target)
            for _ in range(6):
                add(pick(['proszę','tylko','teraz','proszę mi','please',''])+' '+a+' '+pick(['','teraz','proszę','please','z danych','dla mnie']),target)
    for kind,fmt in [('WRITER','ODT'),('WRITER','DOCX'),('WRITER','PDF'),('CALC','ODS'),('CALC','XLSX'),('CALC','PDF')]:
        for _ in range(820 if fmt=='PDF' else 490):
            alt=rng.random()<.27
            v=pick(eng if alt else pol)
            noun=pick((writeren if alt else writer) if kind=='WRITER' else (sheeten if alt else sheet))
            if (fmt!='PDF' or kind=='WRITER') and rng.random()<.37:noun=pick(['','plik','dane','budżet','zestawienie','file','wyniki','podsumowanie'])
            suffix=pick(ctxen if alt else ctx) if rng.random()<.32 else ''
            f=pick(items(formats[fmt]))
            chunks=pick([[v,noun,suffix,f],[v,noun,f,suffix],[noun,f],[v,f,noun]])
            add(' '.join(chunks),kind+' '+fmt)
    return list(out.items())
def features(s):
    norm=unicodedata.normalize("NFD",s.lower().replace("ł","l")).encode("ascii","ignore").decode()
    for w in re.findall('[a-z0-9]+',norm):
        yield '='+w
        z='^'+w+'$'
        for i in range(len(z)-2):yield z[i:i+3]

def train():
    data=corpus()
    vocab=sorted(k for k,n in Counter(t for s,_ in data for t in set(features(s))).items() if n>=2)
    tokens=['<bos>','<eos>']+sorted(set(' '.join(dict(data).values()).split()))
    X=np.zeros((len(data),len(vocab)),dtype='f')
    Y=np.full((len(data),4),1,dtype='i')
    lookup={w:i for i,w in enumerate(vocab)}
    for j,(text,target) in enumerate(data):
        for f in features(text):
            if f in lookup:X[j,lookup[f]]=2 if f.startswith('=') else 1
        Y[j,:]=[0]+[tokens.index(w) for w in target.split()]+[1]*(3-len(target.split()))
    X/=np.maximum(1,np.linalg.norm(X,axis=1,keepdims=True))
    dim=48
    def rand(*shape):return (rng.standard_normal(shape)*.09).astype('f')
    P=dict(W=rand(len(vocab),dim),R=rand(dim,dim),E=rand(len(tokens),dim),U=rand(dim,len(tokens)),b=np.zeros(dim,'f'),c=np.zeros(len(tokens),'f'))
    M={k:np.zeros_like(v) for k,v in P.items()};V={k:np.zeros_like(v) for k,v in P.items()}
    step=0
    eye=np.eye(len(tokens),dtype='f')
    for epoch in range(26):
        order=rng.permutation(len(data))
        for j in range(0,len(data),128):
            ids=order[j:j+128];x=X[ids];y=Y[ids];step+=1
            g={k:np.zeros_like(v) for k,v in P.items()}
            context=x@P['W']+P['b']
            h0=np.zeros_like(context)
            tape=[]
            for t in range(3):
                tok=eye[y[:,t]]
                ht=np.tanh(context+h0@P['R']+tok@P['E'])
                pred=ht@P['U']+P['c']
                prob=np.exp(pred-pred.max(1,keepdims=True))
                prob/=prob.sum(1,keepdims=True)
                dp=(prob-eye[y[:,t+1]])/len(x)
                if t:dp[y[:,t]==1]=0
                tape.append((ht,h0,tok,dp));h0=ht
            carry=0;dc=0
            for ht,h0,tok,dp in reversed(tape):
                g['U']+=ht.T@dp;g['c']+=dp.sum(0)
                dh=(dp@P['U'].T+carry)*(1-ht*ht)
                g['R']+=h0.T@dh;g['E']+=tok.T@dh
                carry=dh@P['R'].T;dc+=dh
            g['W']=x.T@dc;g['b']=dc.sum(0)
            for k,v in P.items():
                M[k]=.9*M[k]+.1*g[k];V[k]=.999*V[k]+.001*g[k]**2
                v-=(.008 if epoch<19 else .002)*M[k]/(1-.9**step)/(np.sqrt(V[k]/(1-.999**step))+1.e-7)
    def val(name,d):return h.make_tensor_value_info(name,T.FLOAT,[1,d])
    nodes=[]
    def op(name,src,dst):
        nodes.append(h.make_node(name,src.split(),[dst]))
    op('MatMul','features W','ctx')
    op('MatMul','state R','rec')
    op('MatMul','token E','embed')
    op('Add','ctx b','ctx1');op('Add','ctx1 rec','ctx2');op('Add','ctx2 embed','pre')
    op('Tanh','pre','memory');op('MatMul','memory U','head');op('Add','head c','logits')
    nodes.append(h.make_node('Softmax',['logits'],['next'],axis=-1))
    graph=h.make_graph(nodes,'PageVM Polish bilingual conditional RNN decoder',
        [val('features',len(vocab)),val('state',dim),val('token',len(tokens))],
        [val('memory',dim),val('next',len(tokens))],[nh.from_array(a,k) for k,a in P.items()])
    model=h.make_model(graph,producer_name='pagevm',opset_imports=[h.make_opsetid('',17)],ir_version=9)
    checker.check_model(model)
    raw=model.SerializeToString()
    spec=dict(model='PageVM-DSL-RNN-1',hidden=dim,parameters=sum(a.size for a in P.values()),
              train_pairs=len(data),seed=SEED,sha256=hashlib.sha256(raw).hexdigest(),tokens=tokens,vocab=vocab)
    (DEST/'route.onnx').write_bytes(raw)
    (DEST/'route.json').write_text(json.dumps(spec,ensure_ascii=False,separators=(',',':'))+'\n')
    print(len(vocab),len(tokens),len(data),spec['parameters'],spec['sha256'])
if __name__=='__main__':train()

