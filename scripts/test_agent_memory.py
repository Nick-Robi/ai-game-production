from __future__ import annotations
import errno,hashlib,io,json,os,sys,time,unittest;from subprocess import PIPE,Popen,run;from pathlib import Path as P
from contextlib import chdir,redirect_stderr,redirect_stdout,suppress;from unittest.mock import patch;from tempfile \
import TemporaryDirectory as TD;from datetime import datetime;from threading import Barrier,Event,Thread,get_ident
R0=str(ROOT:=P(__file__).resolve().parents[1]);R0 in sys.path or sys.path.insert(0,R0)
from scripts import agent_memory as am,memory_store_io as m;CS,B7,N0,EF,ES,T_FUT,T_27,LT,F,T,NT,OE,RN,_po,_rb,_wb,_xp,\
_ls,_ss,_cf,_lk,JL,JD,VE,_wt,_pe,_st0=("aaaaaaa","bbbbbbb",*(f"2026-12-{x}:00:00Z" for x in ("27T12","30T12","28T00","3"
"1T00")),"2027-01-05T00:00:00Z",m.DEFAULT_LOCK_TIMEOUT_S,False,True,os.name=="nt",OSError,os.rename,patch.object,P.\
read_bytes,P.write_bytes,P.exists,am.load_store,am.save_store,am.compute_file_sha256,m.store_lock,json.loads,json.dumps,
ValueError,lambda p,s:p.write_text(s,"utf-8"),lambda o,a,f:_po(o,a,side_effect=f),lambda g,v:g.__setitem__(0,v));QC,CC=\
{"commit_sha":CS},{"current_commit_sha":CS};AL,NR,V,R,E,EN,AC,IC,SV,EVP,TE,TL,MC,AR,DD,CT,EFM,EFC,SPC,INV,MF,IDD,ARR,\
EDM,INU,EFT,STL,MSB,SS,EXP,FD,II,IVC,SLT,PEB,ALS,ACT,SPR,SVS,LDS,SLK,RA,EX,AU,IEP,LJO,VF,HF,JMD,USV,ISV,IVO,IES,FRA,\
EAE,SSE,CDI,DDP=("evidence_path_aliases_store cannot_reuse_inactive_or_expired_id valid recorded errors entries active_"
"contradictions invalidated_contradictions schema_version evidence_path tampered_evidence tampered_entries matched_coun"
"t action_receipt deduplicated contradictory evidence_file_missing evidence_file_conflict store_path_conflict invalidat"
"ed malformed idempotent_duplicate authoritative_receipt_required evidence_digest_mismatch invalid_now_utc evidence_fil"
"e_tampered store_too_large: MAX_STORE_BYTES stale_sha expired future_dated invalidated_ids invalidated_count store_loc"
"k_timeout publish_evidence_bytes aliases_store active store_path_rebound save_store load_store store_lock recorded_at "
"expires_at authoritative_receipt invalid_evidence_path load_json_object verify_evidence_file _hash_fd json_max_depth_e"
"xceeded unsupported_schema_version invalid_schema_version invalid_verified_outcome invalid_evidence_sha256 future_reco"
"rded_at expired_active_entry stale_sha_active_entry cannot_dedup_ineligible_entry duplicate_id_different_payload".split
());_sh,_ids,_ex,_vrf,_sn,_sm,_ws,_r2,_iv_argv=(lambda b:hashlib.sha256(b).hexdigest(),lambda r:[e["id"] for e in r[EN]
],lambda r,k:r["excluded_counts"][k],lambda r:(r[V],r[R],r[E]),lambda p,n=N0:["--store",str(p),"--now",n],lambda p:{e[
"id"]:e["status"] for e in _ls(p)[EN]},lambda p,rs,sv=am.SCHEMA_VERSION:(_wt(p,JD({SV:sv,EN:rs})),p)[1],lambda f1,f2:[t.
join(10) for t in [t.start() or t for t in (Thread(target=f) for f in (f1,f2))]],lambda p,i="seed":["invalidate",*_sn(p)
,"--entry-id",i]);SH=_sh(b"p");_entry,_PY,_row,_rec_argv,_run_cli,_LH,_mklink,_rmlink=((lambda i,d=SH,*,sk="potion_hud_"
"parity",vo="pass",cs=CS,**o:{"id":i,"kind":AR,"scope":"playtest/potion","subject_key":sk,"summary":"HUD ok","commit_sh"
"a":cs,"build_id":"b-1","evidence_sha256":d,"verified_outcome":vo,AU:T,EX:EF,"source_role":"qa","tags":["hud"],**o}),[
sys.executable,"-B",str(ROOT/"scripts/agent_memory.py")],lambda i,s=SH,*,ep=None,**o:{**_entry(i,s,**o),RA:o.get(RA,N0),
"status":ACT,**({} if ep is None else {EVP:str(ep)})},lambda s,i,h=SH,now=N0,exp=EF:["record",*_sn(s,now),"--id",i,"--k"
"ind",AR,"--scope","s","--summary","x","--build-id","b","--commit-sha",CS,"--evidence-sha256",h,"--verified-outcome",
"pass","--expires-at",exp,"--authoritative-receipt"],lambda av:run([*_PY,*av],cwd=ROOT,capture_output=T,text=T),("impo"
"rt json,sys,scripts.agent_memory as a;p,r=sys.argv[1:3]\nwith a.store_lock(p,10):print('LOCKED',flush=1);input();s=a."
"load_store(p);s['entries']+=[json.loads(r)];a.save_store(p,s)"),lambda d,l:__import__("_winapi").CreateJunction(str(d),
str(l)) if NT else os.symlink(d,l),lambda l:(_xp(l) or m._is_link_dir(l)) and (P.rmdir if NT else P.unlink)(l))
def _wi(cm,fn):
    with cm as v: return fn(v) if fn.__code__.co_argcount-len(fn.__defaults__ or ()) else fn()
def _sr(sw,rv,fn):
    try: sw(); return fn()
    finally: rv()
_sp,_cli,_once,_prof=(lambda cb,fn,r=None:_sr(lambda:sys.setprofile(cb),lambda:sys.setprofile(r),fn)),(lambda av:(o:=
io.StringIO(),e:=io.StringIO(),r:=_wi(redirect_stdout(o),lambda:_wi(redirect_stderr(e),lambda:am.main(av))),e.getvalue
() and (_ for _ in ()).throw(AssertionError(e.getvalue())),(r,o.getvalue()))[-1]),(lambda o,a,pr,cb,af=F:(og:=getattr(o,
a),g:=[],h:=lambda *x:(g.append(None),_st0(g,cb())) if not g and pr(*x) else 0,(_pe(o,a,lambda *x,**k:(0 if af else h(*x
),r:=og(*x,**k),h(*x) if af else 0,r)[-1]),g))[-1]),(lambda nm,st,sw,rv,fn,nf=None:(fl:=[0],cb:=lambda f,e,a:None if e[:
2]!="c_" or getattr(a,"__name__","")!=nm else ((_st0(fl,1),sw()) if e[2]=="c" and (nf is None or f.f_code.co_name==nf)
and not fl[0] else ((_st0(fl,2),rv()) if e[2]=="r" and fl[0]==1 and not st else None)),_sp(cb,lambda:(fn(),fl[0])))[-1])
class AgentMemoryTests(unittest.TestCase):
    def setUp(self):
        td=TD();self.addCleanup(td.cleanup);d=self.d=P(td.name);s=self.s=d/"m";eq,ar,at,nw=(self.assertEqual,self.\
assertRaisesRegex,self.assertTrue,lambda k:k.pop("now",N0));q,a=[lambda p=s,_f=f,**k:_f(p,now_utc=nw(k),**k) for f in (
am.query_entries,am.audit_store)];iv,as_=(lambda p=s,eid=None,**k:am.invalidate_entries(p,entry_id=eid,now_utc=nw(k),**k
),lambda p=s,**k:a(p,strict=T,**k));self.qi,self.okb,self.j,self.D=(lambda p=s,**k:q(p,include_invalidated=T,**k),lambda
p:(q(p)[MC],as_(p)[V],as_(p)[E]),lambda n:d/f"{n}.json",(d,s,eq,ar,at,self.rc,q,a,as_,iv))
    ev,rc,cf,_hold,_race=(lambda self,n,d:(_wb(p:=self.d/n,d),(p,_sh(d)))[1]),(lambda self,i,s=SH,*,ev=None,ev_b=None,
now=N0,st=None,lt=LT,**o:am.record_entry(st or self.s,_entry(i,s,**o),evidence_path=ev,evidence_bytes=ev_b,now_utc=now,
lock_timeout_s=lt)),(lambda self,av,err:(p:=_run_cli(av),j:=JL(p.stdout),self.D[2]((p.returncode,p.stderr,j["verdict"],
j[V],err in j[E]),(1,"","FAIL",F,T)))),(lambda self:(h:=Event(),rl:=Event(),th:=Thread(target=lambda:_wi(_lk(self.s,5),
lambda:(h.set(),rl.wait(5)))),th.start(),self.D[4](h.wait(5)),(rl,th))[-1]),(lambda self,i,s,ev,mut:(e:=Event(),r:=[],t0
:=self._hold(),tw:=Thread(target=lambda:r.append(self.rc(i,s,ev=ev,sk=i,lt=5))),_wi(_pe(am,SLK,lambda *a,**k:(e.set(),
_lk(*a,**k))[1]),lambda:(tw.start(),self.D[4](e.wait(5)))),mut(),t0[0].set(),t0[1].join(5),tw.join(5),r[0])[-1])
    def test_stale_sha_memory_invalidated(self):
        _,s,eq,_,_,rc,q,_,_,_=self.D;(e1,s1),(e2,s2)=self.ev("e1",b'{"ok":true}'),self.ev("e2",b'{"r":1}');r1,r2=rc("a1"
,s1,ev=e1),rc("a2",s2,ev=e2,kind="episodic_outcome",sk="rh");sq,cq,(rc_,o)=q(commit_sha=B7),q(**QC),_cli(["query",*_sn(
s),"--commit-sha",B7]);cs=JL(o);eq((r1[V],r2[V],sq[V],_ex(sq,SS)>=2,sq[MC],sq[EN],rc_,cs[MC],_ex(cs,SS),cq[V],cq[MC],set
(_ids(cq))),(T,T,T,T,0,[],0,0,2,T,2,{"a1","a2"}))
    def test_anti_poisoning_authority_placeholders_and_dedup(self):
        _,s,eq,_,_,rc,*_=self.D;ep,sha=self.ev("r",b"1");ah,EK,sn="ah","evidence_sha256","self_note";en=lambda d=sha,\
**o:_entry("b",d,**o);re_=lambda pl,ev=None:am.record_entry(s,pl,evidence_path=ev,now_utc=N0);fb=lambda k,vs,e:[(en(**{
k:v}),e) for v in vs];om=_entry("na",sha);del om[AU];rb_=lambda:_xp(s) and _rb(s);rej=lambda p,x,ev=None:(b:=rb_(),r:=
re_(p,ev),eq((r[V],any(x in e for e in r[E]),rb_()),(F,T,b)));[rej(*t) for t in [(om,ARR),(om,ARR,ep),*fb("vo",(
"unverified","assumed"),IVO),*fb(sn,(T,),f"{sn}_forbidden"),*fb(sn,("false",0),f"invalid_{sn}_type"),*fb(AU,(F,1),ARR),
*((en(d),e) for d,e in (("",IES),("deadbeef",IES),*((c*64,"placeholder_evidence_digest") for c in "0af"))),(en("01"*32),
EDM,ep),*fb("cs",("12345","ABCDEF1"),"invalid_commit_sha"),*fb(EX,("2026-12-27T11:59:59Z",N0),"entry_already_expired")]
];a0=_entry(ah,sha,self_note=F);del a0[EK];t13="2026-12-27T13:00:00Z";ok,dd=(re_(a0,ep),rc(ah,sha,ev=ep,now=t13,
recorded_at=t13,expires_at=T_27));oe=ok["entry"];eq((ok[V],ok[R],oe[EK],oe[EVP],dd[V]&dd[R]&dd[IDD]&dd[DD],len(_ls(s)[EN
])),(T,T,sha,str(ep.resolve()),T,1));[rej(_entry(ah,sha,**o),f"{DDP}:{ah}",ep) for o in ({"summary":"M"},{"cs":B7})]
    def test_evidence_path_tamper_deletion_audit_and_include_invalidated(self):
        d,_,eq,_,_,rc,q,a,_,iv_=self.D;qi,e1,s1,e2,s2,eo,ei=self.qi,*self.ev("e1",b'{"ok":1}'),*self.ev("e2",b'{"h":1}'
),"eo","ei";tp=lambda i,s,r:{"id":i,"status":s,"reason":r};[eq((r[V],exp in r[E]),(F,T)) for i,dg,eb,ce,exp in (("b",
"01"*32,str(e1),None,EDM),("m",s1,str(d/"no"),None,EFM),("d",s1,str(d),None,EFM),("c",s1,str(e1),e2,"conflicting_eviden"
"ce_paths")) for r in (rc(i,dg,ev=ce,evidence_path=eb),)];ok1,ok2=rc(eo,s1,**{EVP:str(e1)}),rc(ei,s2,sk="h",**{EVP:str(
e2)});iv,au,qa=iv_(eid=ei),a(strict=F),qi();_wb(e1,b'{"ok":0}');qt,ae1=q(**QC),a()[E];e1.unlink();ae2,qu1=a()[E],q(**QC
)[TL];_wb(e2,b'{"h":0}');qh=qi();e2.unlink();qm=qi();eq((ok1[V],ok2[V],ok1["entry"][EVP],iv[II],au[V],set(_ids(qa)),qa[
TL],f"entry[0]:{EFT}:{eo}" in ae1,len(qt[EN]),_ex(qt,TE),qt[TL],f"entry[0]:{EFM}:{eo}" in ae2,qu1,qh[V],qh[EN],_ex(qh,
TE),tp(ei,INV,EFT) in qh[TL],all(set(r)=={"id","status","reason"} for r in qh[TL]),qm[EN],tp(ei,INV,EFM) in qm[TL]),(T,
T,str(e1.resolve()),[ei],T,{eo,ei},[],T,0,1,[tp(eo,ACT,EFT)],T,[tp(eo,ACT,EFM)],T,[],2,T,T,[],T))
    def test_contradiction_invalidation_and_no_reuse_of_inactive_or_expired_ids(self):
        _,s,eq,_,_,r,q,a,_,_=self.D;sc,t="c/p",lambda h:f"2026-12-27T1{h}:00Z";(hb,sr),t13=[{"scope":sc,"sk":x} for x in
"hs"],t("3:00");p1,f1=r("p1",**hb),r("f1",now=t13,vo="fail",**hb);sp1=_ls(s)[EN][0];ri,p2=r("p1",now=t("3:30"),**hb),r(
"p2",now=t("3:45"),**hb);fs={"kind":"failure_signature","vo":"reproduced",**sr};r1,x1=r("r1",**fs),r("x1",now=t("4:00"),
kind="fix_pattern",vo="fixed",**sr);r2,aq=r("r2",now=t("5:00"),**fs),q(now=t("5:30"));e1,rx=r("ex",sk="t",**{EX:ES}),r(
"ex",sk="t",now=ES);cs=_ws(self.j("c"),[_row("c1"),_row("c2",vo="fail")]);ac,r_c,nr,ss_=(a(cs),r("c1",st=cs),lambda x:(
F,F,[f"{NR}:{x}"]),lambda x:x["entry"]["supersedes"]);eq((p1[V],f1[V],f1[IC],ss_(f1),sp1["status"],sp1["invalidation_r"
"eason"],sp1["invalidated_at"],_vrf(ri),ri[DD],p2[V],p2[R],p2[IC],ss_(p2),_ids(q(scope=sc,now=t("3:50"))),r1[V],x1[V],
r2[V],x1[IC],r2[IC],set(_ids(aq)),_ex(aq,INV),e1[V],_vrf(rx),ac[V],len(ac[AC]),_vrf(r_c)),(T,T,["p1"],["p1"],INV,"contr"
"adicted_by:f1",t13,nr("p1"),F,T,T,["f1"],["f1"],["p2"],T,T,T,["r1"],["x1"],{"p2","r2"},4,T,nr("ex"),F,1,nr("c1")))
    def test_ttl_expiry_invalidation_audit_and_malformed_json_guards(self):
        _,s,eq,_,_,rc,q,a,as_,iv=self.D;c1,c2,uh,S="1111111","2222222","u/h","scope";[rc(i,**o) for i,o in (("k",{"cs":
c1,S:"c/h"}),("o",{"cs":c2,S:"c/a","sk":"an"}),("s",{"cs":c1,S:"a/m","sk":"l"}),("t",{"cs":c1,S:uh,"sk":"t",EX:ES}))];\
qn,qe,ns,c3=q(scope=uh)[MC],q(scope=uh,now=ES),iv(),"3333333";rc("d",cs=c3,scope="c/v",sk="sp");iv_d=[iv(**k)[II] for k
in ({"old_commit_sha":c2},{S:"a"},{"eid":"t"},{"keep_commit_sha":c1})];kw={"current_commit_sha":"9999999","now":T_27};\
ao,a2,am_r,b_e=a(**kw),as_(**kw),a(_ws(self.j("mf"),[_row("m1",vo=["pass"]),_row("m2",scope={},kind=[AR],ep="")])),[f"e"
f"ntry[0]:{IEP}","entry[1]:invalid_summary"];eq((qn,qe[MC],_ex(qe,EXP),ns[V],"missing_invalidation_selector" in ns[E],
iv_d,as_(current_commit_sha=c1)[V],ao[V],len(ao["warnings"]),a2[V],all(any(k in e for e in a2[E]) for k in (EAE,SSE)),
am_r[V],{f"entry[0]:{IVO}","entry[1]:invalid_scope",f"entry[1]:{IEP}"}.issubset(am_r[E])),(1,0,1,F,T,[[i] for i in"ostd"
],T,T,2,F,T,F,T));[eq((as_(bp)[E],c_,JL(o_)[E]),(b_e,1,b_e)) for i,v in enumerate(([],{},None,7)) for bp in (_ws(self.j(
f"p{i}"),[{**_row("b0"),EVP:v},_row("b1",summary="")]),) for c_,o_ in (_cli(["audit","--strict",*_sn(bp)]),)]
    def test_os_backed_exclusive_lock_never_steals_live_writer(self):
        d,s,eq,_,at,rc,_,_,as_,iv=self.D;lp,ts,sl=P(f"{s}.lock"),time.time()-300,time.sleep;ut=lambda:os.utime(lp,(ts,ts
));_wb(lp,b"");ut();at(rc("s0",sk="k0")[V]&_xp(lp));ut();wo,br,rs,K,gl,lk=[],Barrier(2),[],dict(cwd=ROOT,stdout=PIPE,
stderr=PIPE,text=T),lambda p:[*p.parent.glob("*.lock")],lambda p:[P(f"{p}.lock")];_wi(Popen([sys.executable,"-B","-c",
_LH,str(s),JD(_row("cp",sk="kp"))],stdin=PIPE,**K),lambda pr:(out:=pr.stdout,inp:=pr.stdin,at(bool(out and inp)),eq(out.
readline(),"LOCKED\n"),[eq(_vrf(r),(F,F,[SLT])) for r in (rc("ct",sk="kt",lt=.12),iv(eid="s0",lock_timeout_s=.12))],tw:=
Thread(target=lambda:wo.append(rc("cw",sk="kw",lt=5))),tw.start(),sl(.08),at(tw.is_alive()),inp.write("GO\n"),inp.flush(
),eq((pr.communicate(timeout=5)[1],pr.returncode),("",0)),tw.join(5)));_wi(_pe(am,LDS,lambda p:(sl(.03),_ls(p))[1]),
lambda:_r2(*[lambda _i=i,_k=k:(br.wait(5),rs.append(rc(_i,sk=_k))) for i,k in (("w1","k1"),("w2","k2"))]));eq((len(wo),
wo[0][V],len(rs),all(r[V] for r in rs),_xp(lp),_rb(lp),set(_sm(s))),(1,T,2,T,T,b"",{"s0","cp","cw","w1","w2"}));(NT and
([eq((ra[V],p0.returncode,er,gl(p),_sm(p),as_(p)[V]),(T,0,"",lk(p),{**({"seed":ACT if r_ else INV} if sd else {}),"wa":
ACT,**({"wb":ACT} if r_ else {})},T)) for t,a_,b_,r_,sd in (("pd","",".",T,T),("dp",".","",T,F),("ps",""," ",F,T),("sp",
" ","",F,T)) for p in (d/f"{t}/d",) if not p.parent.mkdir() and (not sd or not at(rc("seed",st=p,sk="ks")[V])) for cm,
pr_ in (_once(m,SVS,lambda *_:T,lambda _a=(_rec_argv(f"{p}{b_}","wb") if r_ else _iv_argv(f"{p}{b_}")):(lambda p_:(sl(
.25),at(p_.poll() is None),p_)[-1])(Popen([*_PY,*_a],**K))),) for ra,p0 in ((_wi(cm,lambda:rc("wa",st=f"{p}{a_}",sk="ka"
)),pr_[0]),) for _,er in (p0.communicate(timeout=10),)],p:=d/"a/d",eq((rc("ad",st=f"{p}::$DATA")[V],gl(p)),(T,lk(p)))))
    def test_prewrite_max_store_bytes_rejects_without_corruption(self):
        d,s,eq,ar,at,rc,q,a,_,iv=self.D;at(rc("sz1")[V]);bf=_rb(s);r,w=_wi(_po(am,MSB,len(bf)+32),lambda:(rc("sz2",sk=
"k2"),iv(eid="sz1",reason="r"*120)));_wi(_po(m,MSB,32),lambda:ar(VE,f"^{STL}",_ss,s,{SV:"1.0.0",EN:[{"x":"y"*64}]}));eq(
(r[V],r[R],w[V],w[R],w[IVC],w[II],_rb(s),a()[V],q()[MC],all(any(e.startswith(STL) for e in x[E]) for x in (r,w)),[*d.
glob(".tmp-agent-mem-*")]),(F,F,F,F,0,[],bf,T,1,T,[]))
    def test_cli_record_query_invalidate_audit_and_error_handling(self):
        eq,j,ef,sha=self.D[2],self.j,*self.ev("e",b"cp");c,sn,rk,au,iv="abcdef1",_sn(j("cs")),"record","audit",\
"invalidate";md,bs=[*sn,"--format","markdown"],[rk,"--kind",AR,"--scope","p/c","--subject-key","hc","--commit-sha",c,
"--build-id","b7","--evidence-path",str(ef),"--verified-outcome","pass","--expires-at",EF];r0,o0=_cli([*bs,*sn,"--id",
"c0","--summary","no"]);r1,o1=_cli([*bs,*md,"--authoritative-receipt","--id","c1","--summary","ok","--source-role","qa",
"--tags","a,b"]);_wt(rj:=j("r"),JD(_entry("c2",sha,cs=c,sk="ef")));r2,_=_cli([rk,*sn,"--entry",str(rj),"--evidence-pa"
"th",str(ef)]);rq,oq=_cli(["query",*md,"--commit-sha",c]);ra,oa=_cli([au,*md,"--current-commit-sha",c,"--strict"]);ri,\
oi=_cli([iv,*md,"--entry-id","c1","--reason","cl"]);_wt(bf:=j("b"),"{bad");rb_,ob_=_cli([au,*_sn(bf)]);bk,pr=(JL(ob_),
_run_cli([au,*sn,"--format","json"]));aj,h=JL(pr.stdout),lambda x:f"# Agent Memory `{x}`: PASS";eq((r0,ARR in JL(o0)[E],
r1,h(rk) in o1,r2,rq,"`c1`" in oq,ra,h(au) in oa,_cli([iv,*sn])[0],ri,h(iv) in oi,rb_,bk["verdict"],bk[V],bool(bk[E]),
pr.returncode,pr.stderr,aj[V],aj["invalidated_entries"]),(1,T,0,T,0,0,T,0,T,1,0,T,1,"FAIL",F,T,0,"",T,1))
    def test_atomic_in_lock_evidence_publication_and_cleanup(self):
        d,s,eq,_,_,rc,q,_,as_,_=self.D;pl,ob,ef,wb=b"a",b"o",d/"p/s",[];sh,rp=_sh(pl),lambda i="p1",**o:rc(i,sh,ev=ef,
ev_b=pl,**o);rl,th=self._hold();tb=Thread(target=lambda:wb.append(rp(lt=5)));tb.start();eq((_vrf(rp(lt=.08)),_xp(ef)),((
F,F,[SLT]),F));rl.set();[t.join(5) for t in (th,tb)];dd,cf,o_=rp(),rc("p2",_sh(ob),ev=ef,ev_b=ob,sk="cf"),d/"p/o";eq((
len(wb),wb[0][V],wb[0][DD],_xp(ef),_cf(ef),q(**QC)[MC],as_(**CC)[V],dd[DD],cf[V],cf[E],_rb(ef),_wi(_po(am,MSB,len(_rb(s)
)+32),lambda:(rc("po",sh,ev=o_,ev_b=pl,sk="o")[V],_xp(o_),rp("ps",sk="s")[V],_rb(ef)))),(1,T,F,T,sh,1,T,T,F,[EFC],pl,(F,
F,F,pl)));ef.unlink();dm,ee,es=rp(),*self.ev("ex",b"1");eq((dm[V],dm[E],_xp(ef),*[(r[V],z in r[E]) for x,y,z in ((d/"x",
"bad","invalid_evidence_bytes"),(None,pl,"evidence_bytes_requires_evidence_path"),(d/"y",b"m",EDM)) for r in (rc("pb",sh
,ev=x,ev_b=y,sk="b"),)],_vrf(self._race("pd",es,ee,ee.unlink)),"pd" in _sm(s)),(F,[EFM],F,*(3*[(F,T)]),(F,F,[EFM]),F))
    def test_future_dated_recorded_at_and_deep_json_guard(self):
        _,s,eq,ar,at,rc,q,a,as_,_=self.D;fk,mx,cd,j={RA:T_FUT,EX:T_27},m.MAX_JSON_DEPTH,m.check_json_depth,self.j;at(rc(
"fa",vo="fail")[V]);f1,st=rc("f1",**fk),_ls(s);st[EN].append(_row("fi",sk="i",**fk));_ss(s,st);q_,ns,f_,m_=(q(),lambda n
:JL("["*n+"1"+"]"*n),j("d"),j("m"));cd(ns(mx));ar(VE,JMD,cd,ns(mx+1));_wt(f_,'{"a":'*5000+'1'+'}'*5000);_wt(m_,f'{{"sc'
f'hema_version":"1.0.0","entries":[{JD(_row("1"))[:-1]},"m":{"["*1100}1{"]"*1100}}}]}}');[ar(VE,JMD,_ls,p) for p in (f_,
m_)];[self.cf([c,*_sn(m_)],JMD) for c in ("audit","query")];r,o=_wi(_po(am,"query_entries",return_value={V:T,EN:(c:=[])}
),lambda:(c.append(c),_cli(["query",*_sn(s)]))[1]);eq((f1[V],f1[R],"recorded_at_in_future" in f1[E],_ids(q_),_ex(q_,FD),
[(x[V],x["future_dated_entries"],f"{FRA}:fi" in x[E]) for x in (a(),as_())],[(x,JL(y)[E]) for av in (_iv_argv(m_,"1"),
_rec_argv(m_,"2")) for x,y in (_cli(av),)],r,(o:=JL(o))[V],bool(o[E])),(F,F,T,["fa"],1,2*[(F,1,T)],2*[(1,[JMD])],1,F,T))
    def test_dedup_ineligible_aliasing_and_utc_offset_overflow_guards(self):
        d,s,eq,ar,at,rc,q,a,as_,_=self.D;al,sf,hl,j=m.aliases_store,os.path.samefile,P.hardlink_to,self.j;([eq((_vrf(r),
r[DD]),((F,F,[f"{CDI}:{i}"]),F)) for i,u in (("df",{RA:T_FUT,EX:T_27}),("ds",{"self_note":T}),("dn",{AU:F})) for ds in (
j(i),) if at(rc(i,st=ds)[V]) or T for st in (_ls(ds),) if st[EN][0].update(u) or _ss(ds,st) or T for r in (rc(i,st=ds),)
],us:=j("u"),ub:=b'{"a":1}',us_:=_sh(ub),ul:=P(f"{us}.lock"),eps:=[us,ul,P(f"{us}.publock"),P(f"{us}.publock.lock"),us.
parent/"sub"/".."/us.name,*([f"{us}{x}" for x in ("."," ",".. .",".lock.",".lock ",".publock.",":ads","::$DATA")] if NT
else [])],[eq((al(ep,us),_vrf(rc("au",us_,st=us,ev=ep,ev_b=ub)),_xp(us),_xp(ul)),(T,(F,F,[AL]),F,F)) for ep in eps],
ctrl:=P(f"{us}x"),eq((al(ctrl,us),rc("ac",us_,st=us,ev=ctrl,ev_b=ub)[V],_xp(us),_rb(ctrl),self.okb(us)),(F,T,T,ub,(1,T,
[]))),at(rc("as")[V]),sb:=_rb(s),lk:=P(f"{s}.lock"),ss:=_cf(s),ls:=_cf(lk),h1:=j("h1"),h2:=j("h2"),hl(h1,s),hl(h2,lk),
at(sf(h1,s)&sf(h2,lk)),mn:=s.name,hs:=h1.name,hl_:=h2.name,_wi(chdir(d),lambda:[(ra:=rc("ae",g,st=sa,ev=ea,sk="a"),eq((
ra[V],ra[E],_rb(s)),(F,[AL],sb))) for sa,ea,g in ((s,s,ss),(s,lk,ls),(mn,s,ss),(s,mn,ss),(mn,hs,ss),(mn,hl_,ls))]),[eq((
_vrf(rc(i,g,sk=i,**kw)),_rb(s),sf(h1,s)),((F,F,[AL]),sb,T)) for i,g,kw in (("am",ss,{EVP:str(s)}),*((f"h{n}",g,kw) for n
,(g,kw) in enumerate(((ss,{"ev":h1}),(ls,{"ev":h2}),(ss,{EVP:str(h1)}),(ls,{EVP:str(h2)}),(ss,{"ev":h1,"ev_b":sb}),(ls,{
"ev":h2,"ev_b":_rb(lk)})),1)))],(NT and ([(rs:=rc("ws",st=s,ev=f"{s}{x}",ev_b=b"x",sk="w"),eq((al(f"{s}{x}",s),rs[V],rs[
E],_rb(s)),(T,F,[AL],sb))) for x in ("."," ",".lock.",".lock ")],rl:=d/"jr",jn:=d/"jl",cl:=m._canon_lock_target,rl.mkdir
(),_mklink(rl,jn),self.addCleanup(_rmlink,jn),js:=rl/"j.json",c:=[0],byp:=lambda e,st:F if (_st0(c,c[0]+1) or c[0]<=2)
else al(e,st),eq((al(jn/"j.json.",js),al(jn/"j.jsonx",js),cl(jn/"j.json.")),(T,F,cl(js))),[(rr:=_wi(_po(m,ALS,**mk),
lambda:(_st0(c,0),rc("wr",g,st=ts,ev=f"{ts}.",ev_b=b,sk="w"))[1]),eq((rr[V],rr[E],_rb(ts) if kp else _xp(ts)),(F,[AL],kp
or F))) for ts,g,b,mk,kp in ((j("r1"),us_,ub,{"side_effect":byp},None),(j("r2"),us_,ub,{"return_value":F},None),(s,ss,sb
,{"side_effect":byp},sb))])),link:=j("sl"),fake:=j("fs"),ores:=P.resolve,_wi(suppress(OE),lambda:(os.symlink(s,link),eq(
rc("ay",ss,ev=link,sk="a")[E],[AL]))),_wi(_po(P,"resolve",lambda p,strict=F:ores(s if p==fake else p,strict=strict)),
lambda:at(al(fake,s))),rw:=lambda i,b,t:(rv:=self.ev(i,b),self._race(i,rv[1],rv[0],lambda:(rv[0].unlink(),hl(rv[0],t))))
[1],w1:=rw("r1",sb,s),w2:=rw("r2",_rb(lk),lk),sb2:=_rb(s),hl_s2:=j("hp"),_ls_s:=_ls(s),qi:="q1 q2 h1 h2".split(),_ls_s[
EN].extend([_row(i,dg,sk=i,ep=p) for i,(dg,p) in zip(qi,((ss,s),(ls,lk),(SH,hl_s2),(ls,h2)))]),_ss(s,_ls_s),hl(hl_s2,s),
tp:=lambda r:[(t["id"],t["reason"]) for t in r[TL]],et:=[(i,AL) for i in qi],qa:=q(),qai:=self.qi(),aa:=as_(),eq((_vrf(
w1),_vrf(w2),sb2,sf(hl_s2,s),qa[MC],_ex(qa,TE),tp(qa),tp(qai),aa[V],{f"entry[{i}]:{AL}:{e}" for i,e in enumerate(qi,1)}.
issubset(aa[E])),((F,F,[AL]),(F,F,[AL]),sb,T,1,4,et,et,F,T)),ie:="invalid_expires_at",[(op_:=_ws(j(f"o{x[:4]}"),[_row(
"o",**{EX:x})]),sa:=_sn(s,x),eq((rc("oe",**{EX:x})[V],rc("or",**{RA:x})[V],_ex(q(op_),MF),a(op_)[E]),(F,F,1,[f"entry[0]"
f":{ie}"])),[ar(VE,f"^{INU}$",fn,nv) for fn in (lambda v:rc("on",now=v),lambda v:q(now=v),lambda v:a(now=v)) for nv in
(x,datetime.fromisoformat(x))],[self.cf(av,er) for av,er in ((_rec_argv(s,"oc",now=x),INU),(_rec_argv(s,"ox",exp=x),ie)
,(["query",*sa],INU),(["audit",*sa],INU))]) for x in ("9999-12-31T23:59:59-01:00","0001-01-01T00:00:00+01:00")])
    def test_ambiguous_duplicate_id_rejected_in_both_orders(self):
        d,_,eq,_,at,rc,q,a0,a,_=self.D;L,qi,j,c1,ds,dc,e1=len,self.qi,self.j,"c1","ds","dc",lambda x:f"entry[1]:{x}";cl\
,vp,sn,cp,cf,dp,aa,bb=(_row(c1,scope="o/s",sk="ck"),_row(ds),_row(ds,self_note=T),_row(dc),_row(dc,vo="fail"),_row("dk")
,_row("aa"),_row("bb",vo="fail"));hc=am._has_active_contradiction;at(hc([cp,cf],cp)&hc([cf,cp],cf));[(sp:=_ws(j(f"d{t}")
,[{**r} for r in (*rs,cl)]),b:=_rb(sp),r:=rc(i,st=sp),qr:=q(sp),au:=a(sp),eq((_vrf(r),r[DD],r[IDD],_rb(sp),qr[V],_ids(qr
),_ex(qr,MF),_ex(qr,CT),L(qr[AC]),L(qi(sp)[EN]),au[V],i in au["duplicate_ids"],f"duplicate_id:{i}" in au[E],L(au[AC])),(
(F,F,[f"duplicate_id_ambiguous:{i}"]),F,F,b,T,[c1],2,2*nc,nc,2 if "sn" in t else 3,F,T,T,nc))) for t,i,rs,nc in (("vsn",
ds,[vp,sn],0),("snv",ds,[sn,vp],0),("pp","dk",[dp,dp],0),("pf",dc,[cp,cf],1),("fp",dc,[cf,cp],1))];[(sp:=_ws(j(f"i{t}"),
[{**r} for r in (*rs,cl)]),b:=_rb(sp),qa:=q(sp),qs:=q(sp,scope=aa["scope"],**QC),qh:=qi(sp),au:=a(sp),ra:=rc("aa",st=sp)
,rb:=rc("bb",st=sp,vo="fail"),b2:=_rb(sp),res:=rc("dd",st=sp),eq((_ids(qa),_ex(qa,CT),L(qa[AC]),qs[EN],_ex(qs,CT),set(
_ids(qh)),_vrf(ra),_vrf(rb),b2,au[V],L(au[AC]),res[V],res[IC],a(sp)[V],set(_ids(q(sp)))),([c1],2,1,[],2,{"aa","bb",c1},(
F,F,[f"{NR}:aa"]),(F,F,[f"{NR}:bb"]),b,F,1,T,["bb"],T,{"aa","dd",c1}))) for t,rs in (("pf",[aa,bb]),("fp",[bb,aa]))];\
ea,sa,eb,sb,et,_=*self.ev("a",b"a"),*self.ev("b",b"b"),*self.ev("t",b"t");em,bp=d/"m",eb.resolve();ae,rb_=(_row("aa",sa
,ep=ea.resolve()),lambda **o:_row("bb",sb,vo="fail",ep=o.pop("ep",bp),**o));[(sp:=_ws(j(f"p{t}"),[{**ae},b]),qt:=q(sp,
**QC),rd:=rc("aa",sa,st=sp,ev=ea),u:=a(sp,**CC),w:=a0(sp,**CC),eq((qt[MC],_ids(qt),_ex(qt,k),_ex(qt,CT),L(qt[AC]),rd[V],
rd[DD],rd[E],u[V],e in u[E],L(u[AC]),L(w[AC]),w[V],not f or e in w["warnings"],L(a(sp)[AC])*(t==SS)),(0,[],2,2,1,F,F,[
f"{NR}:aa"],F,T,1,1,F,T,0) if l else (1,["aa"],1,0,0,T,T,[],F,T,0,0,f,T,int(t==SS)))) for t,b,k,e,l,f in (("m",rb_(ep=em
),TE,e1(f"{EFM}:bb"),F,F),("t",rb_(ep=et),TE,e1(f"{EFT}:bb"),F,F),(SS,rb_(cs=B7),SS,f"{SSE}:bb",F,T),(EXP,rb_(**{RA:"20"
"25-12-31T00:00:00Z",EX:"2026-01-01T00:00:00Z"}),EXP,f"{EAE}:bb",F,T),("f",rb_(**{RA:T_FUT,EX:T_27}),FD,f"{FRA}:bb",F,F)
,("u",rb_(**{AU:F}),MF,e1(ARR),F,F),("l",rb_(),CT,"active_contradiction:playtest/potion:potion_hud_parity:aa:bb",T,F))];
        r=q(n:=_ws(j("n"),[_row("1"),_row("2",kind="fix_pattern",vo="fixed")]));eq((L(r[EN]),_ex(r,CT),a(n)[V]),(2,0,T))
    def test_cross_store_atomic_evidence_and_rollback_races(self):
        d,_,eq,_,at,rc_,_,_,as_,_=self.D;bo,bs,okb,o1,j,MB,ms=(b"o",b"s",self.okb,(1,T,[]),self.j,m.MAX_STORE_BYTES,
lambda v:setattr(am,MSB,v));rb=lambda i,b,st,ev,k="k":rc_(i,_sh(b),st=st,ev=ev,ev_b=b,sk=k);self.addCleanup(ms,MB);lo,\
la=(os,"link") if NT else (m,"_atomic_link_new");ol,al,peb,RP,bh=os.link,m.aliases_store,getattr(m,PEB),os.replace,_sh(
bo);([eq((_wi(_once(o,a,lambda *x,_p=(ev if ix==0 else sx),_k=ix:P(x[_k])==_p,lambda _y=sy,_x=sx:rb("s",bs,_y,_x),af)[0]
,lambda:_vrf(rb("o",bo,sx,ev))),_xp(ev),_rb(sx),okb(sy)),((F,F,[SPC]),F,bs,o1)) for t,o,a,ix,af in (("p",m,PEB,0,T),("s"
,lo,la,1,F)) for sx,sy,ev in ((j(f"f{t}"),j(f"o{t}"),d/f"e{t}"),)],[eq((okb(sr),_rb(sev),rl[V],(as_(sl)[V],_xp(sl)) if
ok else (rl[E],_xp(sl))),(o1,br,ok,(T,T) if ok else ([EFC],F))) for t,bl,br,ok in (("d",b"l",b"r",F),("s",b"s",b"s",T))
for sl,sr,sev in ((j(f"l{t}"),j(f"r{t}"),d/f"s{t}"),) for rl in (_wi(_once(lo,la,lambda _,dst,_e=sev:P(dst)==_e,lambda
_r=sr,_e=sev,_b=br:rb("r",_b,_r,_e))[0],lambda:rb("l",bl,sl,sev)),)],sa:=j("pa"),sb:=j("pb"),ep:=d/"pp",at(rb("b",bo,sb,
ep)[V]),rp:=_wi(_po(am,MSB,64),lambda:rb("a",bo,sa,ep)),eq((rp[V],rp[R],rp[E][0].startswith(STL),_xp(sa),_rb(ep),okb(sb
)),(F,F,T,F,bo,o1)),[eq((r_[0][V],ra[V],ra[R],ra[E][0].startswith(we),_xp(sa_),_rb(ev_),okb(sb_)),(T,F,F,T,F,wv,o1)) for
tg,cb,wv,we in (("p",lambda s,e:(rb("b",bo,s,e),ms(64))[0],bo,STL),("r",lambda s,e:(e.unlink(),rb("b",b"x",s,e))[1],b"x"
,EDM)) for sa_,sb_,ev_ in ((j(f"28{tg}a"),j(f"28{tg}b"),d/f"28{tg}"),) for cm,r_ in (_once(m,PEB,lambda p,*_,_e=ev_:P(p)
==_e,lambda _c=cb,_s=sb_,_e=ev_:_c(_s,_e),T),) for ra in ((_wi(cm,lambda:rb("a",bo,sa_,ev_)),ms(MB))[0],)],[eq((ra[V],ra
[E],_xp(e_),(_rb(e_),okb(b_)) if kp else (F,(0,T,[]))),(F,[SPR],kp,(bo,o1) if kp else (F,(0,T,[])))) for tg,kp,md in ((
"ur",F,0),("pr",T,1),("br",T,2),("el",T,3)) for a_,b_,e_ in ((j(f"t{tg}a"),j(f"t{tg}b"),d/f"t{tg}"),) if not at(rc_("s",
st=a_,sk="ks")[V]) for t_ in ([0],) for ra in (_sp(lambda f,e,a,_m=md,_s=b_,_e=e_,_t=t_:((_st0(_t,1),rc_("b",bh,st=_s,ev
=_e)) if _m==3 and _t[0]==0 and e=="c_return" and a is ol and _xp(_e) else ((_st0(_t,2),_m==1 and rc_("b",bh,st=_s,ev=_e
),_m==2 and rb("b",bo,_s,_e),os.utime(_e,(17e8,17e8))) if e=="c_call" and a is RP and _t[0]<2 else None)),lambda:rb("a",
bo,a_,e_)),)],bu:=b"u",bj:=b'{"schema_version":"1.0.0","entries":[]}\n',rb_:=lambda p:_rb(p) if p and _xp(p) else b"",[
eq((r_[V],r_[E],*((_sm(a_),as_(a_)[V]) if _xp(a_) else ({},T)),rb_(tn and tn[0]),rb_(e_)),(F,[SPR],{"s":ACT} if md in (0
,2,3) else {},T,bu if ie else (bj if md==1 else b""),b"") if md!=4 else (T,[],{"s":ACT,"a":ACT},T,bu,bo)) for md,ie in (
(0,F),(1,F),(2,F),(3,T),(4,T)) for td_ in (d/f"c44_{md}",) if not td_.mkdir() for a_,e_,tn,dn in ((td_/"l",td_/"e",[],
[F]),) if md==1 or not at(rc_("s",st=a_,sk="ks")[V]) for r_ in (_sp(lambda f,e,a,_m=md,_i=ie,_d=td_,_s=a_,_t=tn,_dn=dn:
None if _dn[0] else ((_st0(_dn,T),(lambda tm:(_t.append(tm),tm.rename(_d/"og"),_wb(tm,bu if _i else bj)))(next(_d.glob(
".tmp-mem-ev-*" if _i else ".tmp-agent-mem-*")))) if (e=="c_call" and ((_m==0 and a is RP) or (_m in (1,3) and a is ol))
) or (e=="c_return" and _m==4 and a is ol) else ((_st0(_dn,T),_wb(_s,bj)) if e=="c_return" and _m==2 and a is RP else
None)),lambda:rb("a",bo,a_,e_) if ie else rc_("a",st=a_,sk="ka")),)],oa:=j("oa"),ob:=j("ob"),mx:=d/"mx",ms_:=j("ms"),olk
:=P(f"{oa}.lock"),[eq((al(p,ob),_vrf(rb("b",b"",ob,p)),peb(p,b"",_sh(b"")),_xp(olk)),(T,(F,F,[AL]),(F,AL),F)) for p in (
olk,P(f"{oa}.publock"),*([f"{olk}.",f"{olk} ",f"{olk}::$DATA"] if NT else []))],eq((_wi(_lk(oa),lambda:olk.stat().\
st_size),al(d/"f.data",oa),_wi(_po(am,MSB,64),lambda:rb("a",b"x",oa,d/"ok")[V]),_rb(olk)),(0,F,F,b"")),[(s1:=j(f"1{t}"),
s2:=j(f"2{t}"),tev:=d/f"t{t}",bar:=Barrier(2),o:=[],_r2(lambda:(bar.wait(5),o.append((s1,rb("t1",b1,s1,tev,"t1")))),
lambda:(bar.wait(5),o.append((s2,rb("t2",b2,s2,tev,"t2"))))),eq((sum(r[V] for _,r in o),all(as_(s)[V] for s,r in o if r[
V]),all(r[E]==[EFC] and not _xp(s) for s,r in o if not r[V])),(w_,T,T))) for t,b1,b2,w_ in (("d",b"l",b"r",1),("s",b"s",
b"s",2))],[(bar:=Barrier(2),mo:=[],tid:=[0],ap:=lambda i,b,s,e:mo.append((s,e,b,rb(i,b,s,e,i))),_wi(_pe(os,"link",lambda
src,dst,*a,_t=tg,_i=tid,**k:m._raise(OE(errno.EPERM,"e")) if get_ident()==_i[0] and P(dst).name==_t.name else ol(src,dst
,*a,**k)),lambda:_r2(lambda:(_st0(tid,get_ident()),bar.wait(5),ap("m1",b"a",s1,e1)),lambda:(bar.wait(5),ap("m2",b"b",s2,
e2)))),ws:=[(s,e,p) for s,e,p,r in mo if r[V]],ls:=[(s,r) for s,_,_,r in mo if not r[V]],eq((len(ws),len(ls),okb(ws[0][0
]),_rb(ws[0][1]),ls[0][1][E][0] in (EFC,le)),(1,1,o1,ws[0][2],T))) for s1,e1,s2,e2,tg,le in ((j("m1"),mx,j("m2"),mx,mx,
EFC),(ms_,d/"e",j("my"),ms_,ms_,SPC))],oo:=os.open,op:=[],wf:=os.O_WRONLY|os.O_RDWR|os.O_CREAT,_co:=lambda p,*a,**k:(op.
append(str(p)) if a and (a[0]&wf) and (q:=P(p)).name[:5]!=".tmp-" and q.suffix in (".dat",".json") else 0,oo(p,*a,**k))[
1],_wi(_pe(os,"link",OE(errno.EOPNOTSUPP,"")),lambda:_wi(_pe(os,"open",_co),lambda:(r1:=rb("f1",b"1",sf:=j("f1"),ef:=d/
"f.dat"),r2:=rb("f2",b"2",j("f2"),ef,"k2"),eq((r1[V],_rb(ef),as_(sf)[V],r2[V],r2[E],op,[*d.glob(".tmp-*")]),(T,b"1",T,F,
[EFC],[],[])),[(fa:=j(f"a{t}"),fb:=j(f"b{t}"),fe:=d/f"e{t}.dat",cb:=lambda _s=fb,_e=fe,_p=pl:rb("b",_p,_s,_e),cm_:=_once
(*((os,"rename",lambda _,dst,_e=fe:P(dst)==_e) if NT else (m,SLK,lambda p,*_,_e=fe:str(p)==f"{_e}.publock")),cb),r_:=_wi
(cm_[0],lambda:rb("a",b"f",fa,fe)),eq((cm_[1][0][V],okb(fb),_rb(fe),r_[V],(as_(fa)[V] if oa_ else r_[E],_xp(fa)),op),(T,
o1,pl,oa_,(T,T) if oa_ else ([EFC],F),[]))) for t,pl,oa_ in (("e",b"",F),("s",b"f",T),("o",b"x",F))]))))
    def test_strict_schema_version_enforcement_across_commands(self):
        d,_,eq,ar,_,rc,q_,_,as_,iv=self.D;r_,cl,v2,bs=[_row("s1")],"brk v2 inv emp".split(),"2.0.0",b"sp";hs=_sh(bs);[(
_wt(p:=self.j(t),JD(c)),sn:=_sn(p),ar(VE,f"^{x}$",_ls,p),b:=_rb(p),en:=d/f"e{t}",r:=rc("s2",hs,st=p,ev=en,ev_b=bs,sk="k"
),q:=q_(p),i:=iv(p,"s1"),au:=as_(p),eq((_vrf(r),_xp(en),q[V],q[EN],q[E],i[V],i[IVC],i[E],au[V],x in au[E],_rb(p)),((F,F,
[x]),F,F,[],[x],F,0,[x],F,T,b)),[(self.cf(av,x),eq(_rb(p),b)) for av in ((_rec_argv(p,"s3"),["query",*sn],_iv_argv(p,"s"
"1"),["audit",*sn,"--strict"]) if t in cl else ())]) for t,c,x in (*[(k,{SV:v,EN:r_ if k!="pad" else []},f"{USV}:{v}")
for k,v in (("brk","broken"),("v2",v2),("inv","invalid"),("pad"," 1.0.0 "))],*[(k,{**({} if k=="mis" else {SV:v}),EN:[]}
,ISV) for k,v in (("emp",""),("non",None),("int",1),("mis",0))])];ar(VE,f"^{USV}:2\\.0\\.0$",_ss,d/"b",{SV:v2,EN:[]})
    def test_parent_redirection_and_direct_parent_swap_rebound(self):
        d,_,eq,ar,at,rc,q,_,as_,iv=self.D;nx,BP,BF,BK,SA,AT=(iter(range(999)).__next__,b"pass",b"fail",b"keep",_sh(b"a"
),lambda *_,**__:T);mk,ac,av,swj,lj,fa,fi,pmk,sd,ra_=(lambda n:((p:=d/n).mkdir(),p)[1],self.addCleanup,lambda p:as_(p)[
V],lambda j,t:(_rmlink(j),_mklink(t,j)),lambda x,y:(_mklink(x,y),ac(_rmlink,y)),lambda p:rc("wa",st=p,sk="ka"),lambda p:
iv(p,"seed"),lambda t:(mk(f"{t}l"),mk(f"{t}r"),d/f"{t}p"),lambda p,i=None:at(rc("seed",st=p,sk="ks")[V]&(T if i is None
else rc(i,st=p,sk=f"k{i}")[V])),lambda a,b:rc("wa",SA,st=a,ev=b,ev_b=b"a",sk="ka"));S0={"seed":INV};[eq((ra[V],pb.\
returncode,pb.stderr,_sm(sl),_sm(sr),av(sl),av(sr)),(T,0,"",{"seed":ACT,"wa":ACT} if a_ else S0,{"seed":ACT,"wb":ACT} if
b_ else S0,T,T)) for t,a_,b_ in (("rr",T,T),("ri",T,F),("ir",F,T)) for L,R_,J in (pmk(f"p{t}"),) if lj(L,J) for sl,sr,sj
in ((L/"s",R_/"s",J/"s"),) if (sd(sl),sd(sr)) for cm,pr in (_once(m,SVS,AT,lambda _j=J,_r=R_,_a=(_rec_argv(sj,"wb") if
b_ else _iv_argv(sj)):(swj(_j,_r),_run_cli(_a))[-1]),) for ra,pb in ((_wi(cm,lambda:fa(sj) if a_ else fi(sj)),pr[0]),)]
        L,R_,Jd=pmk("sw");Lo,sl,sr,jds=d/"lo",L/"s",R_/"s",Jd/"s";sd(sl);sd(sr,"rb");rb_b=_rb(sr);lj(L,Jd);_wi(_lk(jds),
lambda:(swj(Jd,R_),ar(VE,f"^{SPR}$",_ss,jds,_ls(sl))));hf,hs=self.ev("h",BP);ovf,ol,olo,eqp,ut=(m.verify_evidence_file,
os.link,m.load_json_object,lambda s:lambda p,*_,**__:P(p)==s,lambda p:os.utime(p,(17e8,17e8)));_wi(_pe(m,"hash_file",
AssertionError),lambda:eq(ovf(hf,hs)[0],"ok"));swp,bad,qa_,re_=(lambda o,a,pr,w,v,fn:(og:=getattr(o,a),_wi(_pe(o,a,
lambda *x,**k:_sr(w,v,lambda:og(*x,**k)) if pr(*x,**k) else og(*x,**k)),fn))[1],lambda o,r,sp:(r[V],any(SPR in x for x
in r[E]),r[MC] if o=="q" else 0)==(F,T,0) if sp else (r[MC]==0 if o=="q" else not r[V]),lambda s,kc=T:(("q",lambda:q(s,
**(QC if kc else {}))),("a",lambda:as_(s,**(CC if kc else {})))),lambda i,s,e:rc(i,hs,st=s,ev=e,sk=f"k{i[1:]}"));chk=(
lambda s,e,w,v,k=None,sp=T:(ops:=(("r",lambda:re_("e2",s,e)),("d",lambda:re_("e1",s,e)),*qa_(s)),wb:=lambda b:lambda:_wb
(e,b),tw:=lambda b:_wi(suppress(OE),wb(b)),[(rf:=_prof("read",z,w_,v_,fn,HF),z and (k is None or _xp(k)) and v(),_wb(e,
BF),at(rf[1]>=1 and bad(o,rf[0],F))) for z,w_,v_ in ((F,w,v),(T,w,v),(F,lambda:tw(BP),lambda:tw(BF))) for o,fn in ops],[
at(bad(o,swp(m,VF,AT,w_,v_,fn),s_)) for w_,v_,s_ in ((w,v,sp),(wb(BP),wb(BF),T)) for o,fn in ops],[(g:=[F],r:=_wi(_pe(am
,LDS,lambda p,_g=g:(x:=_ls(p),_g[0] or (_st0(_g,T),w()),x)[0]),lambda:_wi(_pe(m,VF,lambda *a,_g=g,**kw:(x:=ovf(*a,**kw),
_g[0] and (_st0(_g,F),v()),x)[0]),fn)),g[0] and v(),at(bad(o,r,sp))) for o,fn in ops[2:]],[at(bad(o,r_,sp)) for o,fn in
ops for fl_ in ([0],) for cw in (lambda f,e_,a,_fl=fl_:(_st0(_fl,1),w()) if e_=="call" and f.f_code.co_name=="_ev_meta"
and not _fl[0] else ((_st0(_fl,2),v()) if e_=="return" and f.f_code.co_name=="_confirm_ev" and _fl[0]==1 else None),)
for r_ in (_sp(cw,fn),) if fl_[0]==1 and v() or T],os_:=_ws(mk(f"o{nx()}")/"s",[_row("e1"),_row("op",hs,vo="fail",ep=e)
]),_wb(e,BP),r_e:=lambda:rc("e1",st=os_),r0:=r_e(),r1:=swp(m,"_open_ev_dir",eqp(e.parent),w,v,r_e),[eq((r_[V],r_[E]),(F,
[SPR])) for nw,nv in ((wb(BF),wb(BP)),(lambda:RN(e,d/"mve"),lambda:RN(d/"mve",e))) for fn in (lambda:q(os_,**QC),r_e)
for r_ in (swp(m,VF,AT,nw,nv,fn),)],dp:=[0],iq:=[],oq:=_wi(_pe(m,VF,lambda *a:(_st0(dp,dp[0]+1),x:=(iq.append(q(s)),ovf(
*a))[1] if dp[0]==1 else _sr(w,v,lambda:ovf(*a)) if dp[0]==2 else ovf(*a),_st0(dp,dp[0]-1),x)[1]),lambda:q(s)),_wb(e,BF)
,eq((r0[V],r0[E],r1[V],r1[E],iq[0][V],iq[0][E],oq[V],oq[E],oq[EN]),(F,[f"{NR}:e1"],F,[SPR],F,[SPR],F,[SPR],[]))))
        if not NT:
            (sr_:=lambda n,s1="",s2="":(z:=pmk(f"p{nx()}"),l:=z[0]/"s",r:=z[1]/"s",w:=lambda:(RN(z[0],z[2]),RN(z[1],z[0]
) if n else os.symlink(z[1],z[0])),v:=lambda:(RN(z[0],z[1]) if n else os.unlink(z[0]),RN(z[2],z[0])),ac(lambda:_xp(z[2])
and v()),s1!="" and sd(l,s1),s2!="" and sd(r,s2),(*z,l,r,w,v,_rb(l) if s1!="" else None,_rb(r) if s2!="" else None))[-1]
,[eq((r_[V],r_[E],ex and (_xp(Rk/"w") or _xp(Pk/"w")),_rb(l),_rb(r),av(l),av(r)),(F,[SPR],F,lb,rb,T,T)) for at_,af,fn,ex
,rn in (*((SVS,F,f_,F,n_) for f_ in (fa,fi) for n_ in (F,T)),*((a_,f_,lambda p:rc("we",_sh(b"sw"),st=p,ev=p.parent/"w",
ev_b=b"sw",sk="ke"),T,n_) for a_,f_,n_ in ((LDS,T,F),(PEB,T,T),(VF,F,T))),(LDS,T,lambda p:rc("seed",st=p,sk="ks"),F,T),(
LDS,T,lambda p:iv(p,"no"),F,T)) for _,Rk,Pk,l,r,w,v,lb,rb in (sr_(rn,"l","f"),) for r_ in (_wi(_once(m,at_,AT,w,af=af)[0
],lambda:fn(l)),) if v()],[eq((h[0]>=(2 if fr else 1),r_[V],_sm(l),_sm(r),av(l),av(r)),(T,T,{"wa":ACT} if fr else ({
"seed":ACT,"l":ACT,"wa":ACT} if op else {"seed":INV,"l":ACT}),{"seed":ACT,"f":ACT},T,T)) for rn in (T,F) for op,fr in ((
T,F),(F,F),(T,T)) for _,_,_,l,r,w,v,_,_ in (sr_(rn,"" if fr else "l","f"),) for h,a_,pr in (([0],*(("_store_exists",eqp(
l)) if fr else (LJO,lambda p,lb="json",*_,_s=l,**__:lb=="store" and P(p)==_s))),) for r_ in (swp(m,a_,pr,lambda:(_st0(h,
h[0]+1),w()),v,lambda:fa(l) if op else fi(l)),)],[eq((fl,r_[V],r_[E],_rb(Lk/"s"),(not _xp(Pk/"s")) if md=="c" else _rb(
Pk/"s")==lb,md!="k" or not (_xp(Pk/"v") or _xp(Lk/"v")),bool(v()),av(r),T if md=="c" else av(l)),(1,F,[SPR],rb,T,T,T,T,
T)) for rn in (T,F) for md in "rinck" for Lk,_,Pk,l,r,w,v,lb,rb in (sr_(rn,"" if md=="c" else "l","f"),) for r_,fl in (
_wi(_pe(os,"link",OE(errno.EPERM,"e")) if md=="n" else suppress(),lambda:_prof("link" if md=="c" else "replace",T,w,v,
lambda:ra_(l,Lk/"v") if md=="k" else (fi if md=="i" else fa)(l))),)],[eq((fl,r_[V],_rb(s2),av(s1)),(2,T,rb,T)) for n in
(T,F) for md,nm in (("r","replace"),("p","link")) for Lk,_,_,s1,s2,w,v,_,rb in (sr_(n,None,None),) for r_,fl in (_prof(
nm,F,w,v,lambda:fa(s1) if md=="r" else ra_(s1,Lk/"e")),)],[(st_:=l if sd_ else mk(f"p{nx()}")/"s",ed:=Lk/"e",rf:=_prof(
"link",T,w,v,lambda:ra_(st_,Lk/"v")),eq((rf[1],rf[0][V],rf[0][E],_xp(Pk/"v"),_xp(Lk/"v"),_xp(st_)),(1,F,[SPR],F,F,F)),v(
),[_wb(p/"e",BP) for p in (Lk,Rk)],at(re_("e1",st_,ed)[V]),rn and not sd_ and (oe:=m._tx._EvChecker.__exit__,ta:=_wi(
_pe(am,LDS,lambda p:(x:=_ls(p),not _xp(Pk) and (w(),_wb(Pk/"e",BF)),x)[0]),lambda:_wi(_po(m._tx._EvChecker,"__exit__",
lambda s_,*a:_sr(AT,lambda:_xp(Pk) and v(),lambda:oe(s_,*a))),lambda:re_("e1",st_,ed))),eq((ta[V],ta[E],ta[DD]),(F,[SPR
],F)),_wb(ed,BP)),rf0:=_prof("read",T,w,v,lambda:re_("e0",st_,ed),HF),v(),eq((rf0[1],rf0[0][V],rf0[0][E]),(1,F,[SPR])),
_wb(ed,BF),chk(st_,ed,w,v,Pk,rn)) for rn in (T,F) for sd_ in (T,F) for Lk,Rk,Pk,l,_,w,v,_,_ in (sr_(rn),)],t0_:=sr_(T,
"l","f"),_prof("replace",T,t0_[5],t0_[6],lambda:ar(VE,f"^{SPR}$",_ss,t0_[3],_ls(t0_[3]))),eq((_rb(t0_[2]/"s"),_rb(t0_[0
]/"s"),bool(t0_[6]()),av(t0_[3]),av(t0_[4])),(t0_[7],t0_[8],T,T,T)),fl_:=lambda p:sorted(x.name for x in p.iterdir() if
x.is_file() and x.suffix!=".lock"),[(ep:=mk(sm)/"e",sb:=d/f"b{sm}",ul:=[],dn:=[0],br:=[],xl:=["s"] if sm=="p" else [],
pl:="s.publock.lock",hp:=lambda f,e,a:(fc:=f.f_code,ln:=P(f.f_back.f_locals["lp"]).name if fc.co_name=="_unlock_close"
else "",ln.startswith("s.") and (e=="call" and ul.append((ln,fl_(Pk if _xp(Pk) else Lk),fl_(ep.parent))),e=="return" and
sm=="t" and dn[0]==1 and ln==pl and (_st0(dn,2),_sp(None,lambda:br.append(rc("b",_sh(b"x"),st=sb,ev=l,ev_b=b"x",sk="kb")
),hp))),(not dn[0] and ((sm in "lt" and a is ol and e=="c_call") or (sm in "wp" and fc==m._active_dir_fd.__code__ and e
=="return" and pl[:-5] in str(f.f_locals["p"]))) and _xp(ep)) and (_st0(dn,1),w() if sm in "lw" else (ut(ep) if sm=="t"
else _ws(l,[])))),r_:=_sp(hp,lambda:ra_(l,ep)),_xp(Pk) and v(),eq((r_[V],r_[E],ul,_xp(ep),*(br and (br[0][V],br[0][E],
_rb(l),av(sb)))),(F,[SPC if sm=="p" else SPR],[(pl,xl,[]),("s.lock",["s"] if sm=="t" else xl,[])],F,*((T,[],b"x",T) if
sm=="t" else ())))) for sm in "lwtp" for Lk,_,Pk,l,_,w,v,_,_ in (sr_(T),)],[at(bad(o,swp(m,LJO,eqp(l),w,v,fn),T)) for rn
in (T,F) for _,_,_,l,_,w,v,_,_ in (sr_(rn,"l","f"),) for o,fn in qa_(l)],hasattr(os,"mkfifo") and (fd_:=mk("ff"),fs_:=[
fd_/x for x in "e s l.lock n x.evtx.lock j x".split()],f5:=fs_[5],[os.mkfifo(p) for p in fs_[:5]],tm:=time.monotonic,t0
:=tm(),rs_:=[rc(f"f{k}{b}",SA,st=f5,ev=fs_[k],ev_b=b"a" if b else None) for k,b in ((0,1),(0,0),(6,1))],l_:=lambda p:_wi
(_lk(p,.5),AT),[ar(VE,f"invalid_{rx}_path",fn,*fa_) for rx,fn,*fa_ in (("entry",olo,fs_[3],"entry"),("store",_ls,fs_[1])
,("store",l_,fd_/"l"))],l_(f5),eq(([(x[V],x[E]) for x in rs_],_xp(fs_[6]),tm()-t0<1),(3*[(F,[IEP])],F,T))))
        else:
            ar_,o1,os_,rid=self.assertRaises,m._is_link_dir,m._stat_id,m._stat_id(R_);(_wi(_lk(sl),lambda:ar_(OE,RN,L,Lo
)),[eq((r_[V],r_[E],_rb(sr),av(sr)),(F,[SPR],rb_b,T)) for a_,rep,fn in (("_is_link_dir",lambda f:lambda p:T if f[0] and
p==L else o1(p),lambda:fa(sl)),("_stat_id",lambda f:lambda p,*a:rid if f[0] and p==L else os_(p,*a),lambda:fi(sl))) for
fl in ([F],) for r_ in (_wi(_po(m,a_,rep(fl)),lambda:_wi(_once(m,SVS,AT,lambda:_st0(fl,T))[0],fn)),)],A:=mk("1"),B:=mk(
"2"),J:=d/"j",S:=mk("w"),[(p/"u").mkdir() for p in (A,B)],lj(A,J),[_wb(p,BP) for p in (A/"e",A/"u/e",B/"u/e")],ws_:=S/
"s1",je:=J/"u/e",jw:=lambda:swj(J,B),jv:=lambda:swj(J,A),rd_:=rc("j0",hs,st=S/"s0",ev=J/"e"),_ws(ws_,[_row("e1",hs,sk=
"k1",ep=je)]),_wb(A/"u/e",BF),eq((rd_[V],IEP in rd_[E]),(F,T)),chk(ws_,je,jw,jv),[at(bad(o,swp(m,LJO,eqp(jds),lambda:
swj(Jd,R_),lambda:swj(Jd,L),fn),T)) for o,fn in qa_(jds,F)],[eq((r_[V],r_[MC] if o=="q" else T),(T,1 if o=="q" else T))
for o,fn in qa_(sl,F) for r_ in (swp(m,LJO,eqp(sl),lambda:ar_(OE,RN,L,Lo),AT,fn),)],[(sn:=[],vn:=f"v{af}",tv:=td/vn
,h:=lambda a:(n_:=P(a).name,sn.append(n_),_wb(rd/n_,BK),jw() if jn else ar_(OE,RN,A,d/"wpk")),r_:=_wi(_pe(os,"link",
lambda a,b,*x,**k:(0 if af else h(a),ol(a,b,*x,**k),af and h(a))[1] if P(b)==tv else ol(a,b,*x,**k)),lambda:ra_(S/f"s"
f"{jn}{af}",(J/"u" if jn else A)/vn)),jn and jv(),eq((r_[V],r_[E],_xp(tv),_xp(rd/vn),_rb(rd/sn[0]),[*td.glob(".tmp-*")])
,(F,[SPR],F,F,BK,[]) if jn else (T,[],T,F,BK,[]))) for td,rd,jn in ((A,B,F),(A/"u",B/"u",T)) for af in (0,1)])
        (n:=[0],oa:=m._atomic_link_new,x:=mk("a")/"s",y:=mk("b")/"e",z:=d/"c",xy:=lambda:(_xp(x),_xp(y)),o5:=[0],s5:=[0]
,b2:=[0],h5:=lambda f,e,a:(_st0(s5,1),ut(y)) if s5[0]<1 and a is ol and e=="c_call" and _xp(y) else ((_st0(s5,2),_sp(
None,lambda:(b:=rc("b","",st=z,ev=x),_st0(o5,(*xy(),q(x)[EN],b[V],b[E],av(z)))),h5)) if s5[0]==1 and f.f_code==oa.\
__code__ and e=="return" else 0),r5:=_sp(h5,lambda:ra_(x,y)),e5:=(*xy(),av(z)),r6:=_wi(_pe(m,"_atomic_link_new",lambda a
,b,**k:(r:=oa(a,b,**k),b==x and r and (_st0(b2,rc("b",_cf(x),st=z,ev=x)[V]),ut(y)),r)[0]),lambda:ra_(x,y)),eq((r5[V],r5[
E],o5[0],e5,r6[V]&b2[0]&av(z),r6[E],*xy(),_wi(_pe(m,"_canon_lock_target",lambda p:(_st0(n,n[0]+1),(sr,sl)[n[0]%2])[1]),
lambda:_vrf(fa(sl))),_rb(sr)),(F,[SPR],(F,F,[],F,[EFM,IES],T),(F,F,T),T,[],T,T,(F,F,[SPR]),rb_b)))
if __name__ == "__main__": unittest.main()
