import{_ as V,E as re}from"./SectionCard.vue_vue_type_script_setup_true_lang-CrlLL7i4.js";import{A as J}from"./Alert-CTQkTmk3.js";import{d as X,o as i,f as c,g as r,D,a1 as m,a0 as P,F as T,j as C,x as B,al as ue,am as pe,an as ge,ao as fe,ap as _e,aq as he,V as U,W as k,Y as A,$ as ve,ar as Q,Z as xe,as as ke,a7 as $e,aa as te,a as we,G as me,N as ye,ah as Ce,ai as Se,O as be,r as G,K as ie,k as z,w as N,i as w,n as M,t as x,B as ae,h as O,q as oe,ag as le}from"./index-CzgKDZ4W.js";import{S as se}from"./Select-C5wo9SMd.js";import{S as ze,D as Pe}from"./Spin-D73D8fFw.js";import{f as Y}from"./create-DfCB8pz0.js";import{_ as Be}from"./PageHeader.vue_vue_type_script_setup_true_lang-BI61Oc5U.js";import{u as Re,i as Ne,a as De,b as We,c as qe,d as Ie,e as Oe,f as Le,g as Te}from"./chart-core-thtXeUWh.js";import{d as je,n as L,f as ne}from"./workbench-zjrCOK-z.js";import{R as Ae}from"./refresh-cw-tNjRnQrl.js";import"./use-locale-BGX5ljzh.js";import"./cssr-ZGdKoof2.js";import"./Input-BGXsudj9.js";import"./Pagination-C8yV1kRF.js";import"./create-ref-setter-C4J8sofl.js";import"./CheckboxGroup-C8DGng65.js";import"./Dropdown-CBD113LR.js";import"./ChevronRight-Cdnnsgbw.js";import"./chart-renderer-DN8L3ilc.js";const Me=["id"],Ge=["stop-color"],Ee=["stop-color"],Ve=["viewBox"],Ye=["d","stroke-width"],Xe=["d","stroke-width"],Fe={success:(i(),C(fe)),error:(i(),C(ge)),warning:(i(),C(pe)),info:(i(),C(ue))};var He=X({name:"ProgressCircle",props:{clsPrefix:{type:String,required:!0},status:{type:String,required:!0},strokeWidth:{type:Number,required:!0},fillColor:[String,Object],railColor:String,railStyle:[String,Object],percentage:{type:Number,default:0},offsetDegree:{type:Number,default:0},showIndicator:{type:Boolean,required:!0},indicatorTextColor:String,unit:String,viewBoxWidth:{type:Number,required:!0},gapDegree:{type:Number,required:!0},gapOffsetDegree:{type:Number,default:0}},setup(e,{slots:t}){const y=B(()=>{const a="gradient",{fillColor:l}=e;return typeof l=="object"?`${a}-${_e(JSON.stringify(l))}`:a});function b(a,l,d,v){const{gapDegree:$,viewBoxWidth:S,strokeWidth:_}=e,u=50,f=0,g=u,s=0,I=100,W=50+_/2,R=`M ${W},${W} m ${f},${g}
      a ${u},${u} 0 1 1 ${s},-100
      a ${u},${u} 0 1 1 0,${I}`,q=Math.PI*2*u;return{pathString:R,pathStyle:{stroke:v==="rail"?d:typeof e.fillColor=="object"?`url(#${y.value})`:d,strokeDasharray:`${Math.min(a,100)/100*(q-$)}px ${S*8}px`,strokeDashoffset:`-${$/2}px`,transformOrigin:l?"center":void 0,transform:l?`rotate(${l}deg)`:void 0}}}const n=()=>{const a=typeof e.fillColor=="object",l=a?e.fillColor.stops[0]:"",d=a?e.fillColor.stops[1]:"";return a&&(i(),c("defs",null,[r("linearGradient",{id:y.value,x1:"0%",y1:"100%",x2:"100%",y2:"0%"},[r("stop",{offset:"0%","stop-color":l},null,8,Ge),r("stop",{offset:"100%","stop-color":d},null,8,Ee)],8,Me)]))};return()=>{const{fillColor:a,railColor:l,strokeWidth:d,offsetDegree:v,status:$,percentage:S,showIndicator:_,indicatorTextColor:u,unit:f,gapOffsetDegree:g,clsPrefix:s}=e,{pathString:I,pathStyle:W}=b(100,0,l,"rail"),{pathString:R,pathStyle:q}=b(S,v,a,"fill"),j=100+d;return i(),c("div",{class:m(`${s}-progress-content`),role:"none"},[r("div",{class:m(`${s}-progress-graph`),"aria-hidden":!0},[r("div",{class:m(`${s}-progress-graph-circle`),style:D({transform:g?`rotate(${g}deg)`:void 0})},[(i(),c("svg",{viewBox:`0 0 ${j} ${j}`},[P(()=>n()),r("g",null,[r("path",{class:m(`${s}-progress-graph-circle-rail`),d:I,"stroke-width":d,"stroke-linecap":"round",fill:"none",style:D(W)},null,14,Ye)]),r("g",null,[r("path",{class:m([`${s}-progress-graph-circle-fill`,S===0&&`${s}-progress-graph-circle-fill--empty`]),d:R,"stroke-width":d,"stroke-linecap":"round",fill:"none",style:D(q)},null,14,Xe)])],8,Ve))],6)],2),_?(i(),c("div",{key:0},[t.default?(i(),c("div",{key:0,class:m(`${s}-progress-custom-content`),role:"none"},[P(()=>t.default())],2)):(i(),c(T,{key:1},[$!=="default"?(i(),c("div",{key:0,class:m(`${s}-progress-icon`),"aria-hidden":!0},[(i(),C(he,{clsPrefix:s},{default:()=>Fe[$]},1032,["clsPrefix"]))],2)):(i(),c("div",{key:1,class:m(`${s}-progress-text`),style:D({color:u}),role:"none"},[r("span",{class:m(`${s}-progress-text__percentage`)},[P(()=>S)],2),r("span",{class:m(`${s}-progress-text__unit`)},[P(()=>f)],2)],6))],64))])):P(()=>null)],2)}}});const Ue={success:(i(),C(fe)),error:(i(),C(ge)),warning:(i(),C(pe)),info:(i(),C(ue))};var Ke=X({name:"ProgressLine",props:{clsPrefix:{type:String,required:!0},percentage:{type:Number,default:0},railColor:String,railStyle:[String,Object],fillColor:[String,Object],status:{type:String,required:!0},indicatorPlacement:{type:String,required:!0},indicatorTextColor:String,unit:{type:String,default:"%"},processing:{type:Boolean,required:!0},showIndicator:{type:Boolean,required:!0},height:[String,Number],railBorderRadius:[String,Number],fillBorderRadius:[String,Number]},setup(e,{slots:t}){const y=B(()=>Y(e.height)),b=B(()=>typeof e.fillColor=="object"?`linear-gradient(to right, ${e.fillColor?.stops[0]} , ${e.fillColor?.stops[1]})`:e.fillColor),n=B(()=>e.railBorderRadius!==void 0?Y(e.railBorderRadius):e.height!==void 0?Y(e.height,{c:.5}):""),a=B(()=>e.fillBorderRadius!==void 0?Y(e.fillBorderRadius):e.railBorderRadius!==void 0?Y(e.railBorderRadius):e.height!==void 0?Y(e.height,{c:.5}):"");return()=>{const{indicatorPlacement:l,railColor:d,railStyle:v,percentage:$,unit:S,indicatorTextColor:_,status:u,showIndicator:f,processing:g,clsPrefix:s}=e;return i(),c("div",{class:m(`${s}-progress-content`),role:"none"},[r("div",{class:m(`${s}-progress-graph`),"aria-hidden":!0},[r("div",{class:m([`${s}-progress-graph-line`,{[`${s}-progress-graph-line--indicator-${l}`]:!0}])},[r("div",{class:m(`${s}-progress-graph-line-rail`),style:D([{backgroundColor:d,height:y.value,borderRadius:n.value},v])},[r("div",{class:m([`${s}-progress-graph-line-fill`,g&&`${s}-progress-graph-line-fill--processing`]),style:D({maxWidth:`${e.percentage}%`,background:b.value,height:y.value,lineHeight:y.value,borderRadius:a.value})},[l==="inside"?(i(),c("div",{key:0,class:m(`${s}-progress-graph-line-indicator`),style:D({color:_})},[t.default?(i(),c(T,{key:0},[P(()=>t.default())],64)):(i(),c(T,{key:1},[P(()=>`${$}${S}`)],64))],6)):P(()=>null)],6)],6)],2)],2),f&&l==="outside"?(i(),c("div",{key:0},[t.default?(i(),c("div",{key:0,class:m(`${s}-progress-custom-content`),style:D({color:_}),role:"none"},[P(()=>t.default())],6)):(i(),c(T,{key:1},[u==="default"?(i(),c("div",{key:0,role:"none",class:m(`${s}-progress-icon ${s}-progress-icon--as-text`),style:D({color:_})},[P(()=>$),P(()=>S)],6)):(i(),c("div",{key:1,class:m(`${s}-progress-icon`),"aria-hidden":!0},[(i(),C(he,{clsPrefix:s},{default:()=>Ue[u]},1032,["clsPrefix"]))],2))],64))])):P(()=>null)],2)}}});const Ze=["id"],Je=["stop-color"],Qe=["stop-color"],er=["d","stroke-width"],rr=["d","stroke-width"],tr=["viewBox"];function ce(e,t,y=100){return`m ${y/2} ${y/2-e} a ${e} ${e} 0 1 1 0 ${2*e} a ${e} ${e} 0 1 1 0 -${2*e}`}var ir=X({name:"ProgressMultipleCircle",props:{clsPrefix:{type:String,required:!0},viewBoxWidth:{type:Number,required:!0},percentage:{type:Array,default:[0]},strokeWidth:{type:Number,required:!0},circleGap:{type:Number,required:!0},showIndicator:{type:Boolean,required:!0},fillColor:{type:Array,default:()=>[]},railColor:{type:Array,default:()=>[]},railStyle:{type:Array,default:()=>[]}},setup(e,{slots:t}){const y=B(()=>e.percentage.map((n,a)=>`${Math.PI*n/100*(e.viewBoxWidth/2-e.strokeWidth/2*(1+2*a)-e.circleGap*a)*2}, ${e.viewBoxWidth*8}`)),b=(n,a)=>{const l=e.fillColor[a],d=typeof l=="object"?l.stops[0]:"",v=typeof l=="object"?l.stops[1]:"";return typeof e.fillColor[a]=="object"&&(i(),c("linearGradient",{id:`gradient-${a}`,x1:"100%",y1:"0%",x2:"0%",y2:"100%"},[r("stop",{offset:"0%","stop-color":d},null,8,Je),r("stop",{offset:"100%","stop-color":v},null,8,Qe)],8,Ze))};return()=>{const{viewBoxWidth:n,strokeWidth:a,circleGap:l,showIndicator:d,fillColor:v,railColor:$,railStyle:S,percentage:_,clsPrefix:u}=e;return i(),c("div",{class:m(`${u}-progress-content`),role:"none"},[r("div",{class:m(`${u}-progress-graph`),"aria-hidden":!0},[r("div",{class:m(`${u}-progress-graph-circle`)},[(i(),c("svg",{viewBox:`0 0 ${n} ${n}`},[r("defs",null,[P(()=>_.map((f,g)=>b(f,g)))]),P(()=>_.map((f,g)=>(i(),c("g",{key:g},[r("path",{class:m(`${u}-progress-graph-circle-rail`),d:ce(n/2-a/2*(1+2*g)-l*g,a,n),"stroke-width":a,"stroke-linecap":"round",fill:"none",style:D([{strokeDashoffset:0,stroke:$[g]},S[g]])},null,14,er),r("path",{class:m([`${u}-progress-graph-circle-fill`,f===0&&`${u}-progress-graph-circle-fill--empty`]),d:ce(n/2-a/2*(1+2*g)-l*g,a,n),"stroke-width":a,"stroke-linecap":"round",fill:"none",style:D({strokeDasharray:y.value[g],strokeDashoffset:0,stroke:typeof v[g]=="object"?`url(#gradient-${g})`:v[g]})},null,14,rr)]))))],8,tr))],2)],2),d&&t.default?(i(),c("div",{key:0},[r("div",{class:m(`${u}-progress-text`)},[P(()=>t.default())],2)])):P(()=>null)],2)}}}),ar=U([k("progress",{display:"inline-block"},[k("progress-icon",`
 color: var(--n-icon-color);
 transition: color .3s var(--n-bezier);
 `),A("line",`
 width: 100%;
 display: block;
 `,[k("progress-content",`
 display: flex;
 align-items: center;
 `,[k("progress-graph",{flex:1})]),k("progress-custom-content",{marginLeft:"14px"}),k("progress-icon",`
 width: 30px;
 padding-left: 14px;
 height: var(--n-icon-size-line);
 line-height: var(--n-icon-size-line);
 font-size: var(--n-icon-size-line);
 `,[A("as-text",`
 color: var(--n-text-color-line-outer);
 text-align: center;
 width: 40px;
 font-size: var(--n-font-size);
 padding-left: 4px;
 transition: color .3s var(--n-bezier);
 `)])]),A("circle, dashboard",{width:"120px"},[k("progress-custom-content",`
 position: absolute;
 left: 50%;
 top: 50%;
 transform: translateX(-50%) translateY(-50%);
 display: flex;
 align-items: center;
 justify-content: center;
 `),k("progress-text",`
 position: absolute;
 left: 50%;
 top: 50%;
 transform: translateX(-50%) translateY(-50%);
 display: flex;
 align-items: center;
 color: inherit;
 font-size: var(--n-font-size-circle);
 color: var(--n-text-color-circle);
 font-weight: var(--n-font-weight-circle);
 transition: color .3s var(--n-bezier);
 white-space: nowrap;
 `),k("progress-icon",`
 position: absolute;
 left: 50%;
 top: 50%;
 transform: translateX(-50%) translateY(-50%);
 display: flex;
 align-items: center;
 color: var(--n-icon-color);
 font-size: var(--n-icon-size-circle);
 `)]),A("multiple-circle",`
 width: 200px;
 color: inherit;
 `,[k("progress-text",`
 font-weight: var(--n-font-weight-circle);
 color: var(--n-text-color-circle);
 position: absolute;
 left: 50%;
 top: 50%;
 transform: translateX(-50%) translateY(-50%);
 display: flex;
 align-items: center;
 justify-content: center;
 transition: color .3s var(--n-bezier);
 `)]),k("progress-content",{position:"relative"}),k("progress-graph",{position:"relative"},[k("progress-graph-circle",[U("svg",{verticalAlign:"bottom"}),k("progress-graph-circle-fill",`
 stroke: var(--n-fill-color);
 transition:
 opacity .3s var(--n-bezier),
 stroke .3s var(--n-bezier),
 stroke-dasharray .3s var(--n-bezier);
 `,[A("empty",{opacity:0})]),k("progress-graph-circle-rail",`
 transition: stroke .3s var(--n-bezier);
 overflow: hidden;
 stroke: var(--n-rail-color);
 `)]),k("progress-graph-line",[A("indicator-inside",[k("progress-graph-line-rail",`
 height: 16px;
 line-height: 16px;
 border-radius: 10px;
 `,[k("progress-graph-line-fill",`
 height: inherit;
 border-radius: 10px;
 `),k("progress-graph-line-indicator",`
 background: #0000;
 white-space: nowrap;
 text-align: right;
 margin-left: 14px;
 margin-right: 14px;
 height: inherit;
 font-size: 12px;
 color: var(--n-text-color-line-inner);
 transition: color .3s var(--n-bezier);
 `)])]),A("indicator-inside-label",`
 height: 16px;
 display: flex;
 align-items: center;
 `,[k("progress-graph-line-rail",`
 flex: 1;
 transition: background-color .3s var(--n-bezier);
 `),k("progress-graph-line-indicator",`
 background: var(--n-fill-color);
 font-size: 12px;
 transform: translateZ(0);
 display: flex;
 vertical-align: middle;
 height: 16px;
 line-height: 16px;
 padding: 0 10px;
 border-radius: 10px;
 position: absolute;
 white-space: nowrap;
 color: var(--n-text-color-line-inner);
 transition:
 right .2s var(--n-bezier),
 color .3s var(--n-bezier),
 background-color .3s var(--n-bezier);
 `)]),k("progress-graph-line-rail",`
 position: relative;
 overflow: hidden;
 height: var(--n-rail-height);
 border-radius: 5px;
 background-color: var(--n-rail-color);
 transition: background-color .3s var(--n-bezier);
 `,[k("progress-graph-line-fill",`
 background: var(--n-fill-color);
 position: relative;
 border-radius: 5px;
 height: inherit;
 width: 100%;
 max-width: 0%;
 transition:
 background-color .3s var(--n-bezier),
 max-width .2s var(--n-bezier);
 `,[A("processing",[U("&::after",`
 content: "";
 background-image: var(--n-line-bg-processing);
 animation: progress-processing-animation 2s var(--n-bezier) infinite;
 `)])])])])])]),U("@keyframes progress-processing-animation",`
 0% {
 position: absolute;
 left: 0;
 top: 0;
 bottom: 0;
 right: 100%;
 opacity: 1;
 }
 66% {
 position: absolute;
 left: 0;
 top: 0;
 bottom: 0;
 right: 0;
 opacity: 0;
 }
 100% {
 position: absolute;
 left: 0;
 top: 0;
 bottom: 0;
 right: 0;
 opacity: 0;
 }
 `)]);const or=["aria-valuenow","role"],lr={...ve.props,processing:Boolean,type:{type:String,default:"line"},gapDegree:Number,gapOffsetDegree:Number,status:{type:String,default:"default"},railColor:[String,Array],railStyle:[String,Array],color:[String,Array,Object],viewBoxWidth:{type:Number,default:100},strokeWidth:{type:Number,default:7},percentage:[Number,Array],unit:{type:String,default:"%"},showIndicator:{type:Boolean,default:!0},indicatorPosition:{type:String,default:"outside"},indicatorPlacement:{type:String,default:"outside"},indicatorTextColor:String,circleGap:{type:Number,default:1},height:Number,borderRadius:[String,Number],fillBorderRadius:[String,Number],offsetDegree:Number};var de=X({name:"Progress",props:lr,setup(e){const t=B(()=>e.indicatorPlacement||e.indicatorPosition),y=B(()=>{if(e.gapDegree||e.gapDegree===0)return e.gapDegree;if(e.type==="dashboard")return 75}),{mergedClsPrefixRef:b,inlineThemeDisabled:n}=xe(e),a=ve("Progress","-progress",ar,ke,e,b),l=B(()=>{const{status:v}=e,{common:{cubicBezierEaseInOut:$},self:{fontSize:S,fontSizeCircle:_,railColor:u,railHeight:f,iconSizeCircle:g,iconSizeLine:s,textColorCircle:I,textColorLineInner:W,textColorLineOuter:R,lineBgProcessing:q,fontWeightCircle:j,[te("iconColor",v)]:F,[te("fillColor",v)]:E}}=a.value;return{"--n-bezier":$,"--n-fill-color":E,"--n-font-size":S,"--n-font-size-circle":_,"--n-font-weight-circle":j,"--n-icon-color":F,"--n-icon-size-circle":g,"--n-icon-size-line":s,"--n-line-bg-processing":q,"--n-rail-color":u,"--n-rail-height":f,"--n-text-color-circle":I,"--n-text-color-line-inner":W,"--n-text-color-line-outer":R}}),d=n?$e("progress",B(()=>e.status[0]),l,e):void 0;return{mergedClsPrefix:b,mergedIndicatorPlacement:t,gapDeg:y,cssVars:n?void 0:l,themeClass:d?.themeClass,onRender:d?.onRender}},render(){const{type:e,cssVars:t,indicatorTextColor:y,showIndicator:b,status:n,railColor:a,railStyle:l,color:d,percentage:v,viewBoxWidth:$,strokeWidth:S,mergedIndicatorPlacement:_,unit:u,borderRadius:f,fillBorderRadius:g,height:s,processing:I,circleGap:W,mergedClsPrefix:R,gapDeg:q,gapOffsetDegree:j,themeClass:F,$slots:E,onRender:K}=this;return K?.(),i(),c("div",{class:m([F,`${R}-progress`,`${R}-progress--${e}`,`${R}-progress--${n}`]),style:D(t),"aria-valuemax":100,"aria-valuemin":0,"aria-valuenow":v,role:e==="circle"||e==="line"||e==="dashboard"?"progressbar":"none"},[e==="circle"||e==="dashboard"?(i(),C(He,{key:0,clsPrefix:R,status:n,showIndicator:b,indicatorTextColor:y,railColor:a,fillColor:d,railStyle:l,offsetDegree:this.offsetDegree,percentage:v,viewBoxWidth:$,strokeWidth:S,gapDegree:q===void 0?e==="dashboard"?75:0:q,gapOffsetDegree:j,unit:u},Q(E),1032,["clsPrefix","status","showIndicator","indicatorTextColor","railColor","fillColor","railStyle","offsetDegree","percentage","viewBoxWidth","strokeWidth","gapDegree","gapOffsetDegree","unit"])):(i(),c(T,{key:1},[e==="line"?(i(),C(Ke,{key:0,clsPrefix:R,status:n,showIndicator:b,indicatorTextColor:y,railColor:a,fillColor:d,railStyle:l,percentage:v,processing:I,indicatorPlacement:_,unit:u,fillBorderRadius:g,railBorderRadius:f,height:s},Q(E),1032,["clsPrefix","status","showIndicator","indicatorTextColor","railColor","fillColor","railStyle","percentage","processing","indicatorPlacement","unit","fillBorderRadius","railBorderRadius","height"])):(i(),c(T,{key:1},[e==="multiple-circle"?(i(),C(ir,{key:0,clsPrefix:R,strokeWidth:S,railColor:a,fillColor:d,railStyle:l,viewBoxWidth:$,percentage:v,showIndicator:b,circleGap:W},Q(E),1032,["clsPrefix","strokeWidth","railColor","fillColor","railStyle","viewBoxWidth","percentage","showIndicator","circleGap"])):P(()=>null)],64))],64))],14,or)}});const sr=["aria-label","data-chart"],H=X({__name:"ReportChart",props:{labels:{},series:{},kind:{default:"line"},label:{}},setup(e){Re([Ne,De,We,qe,Ie,Oe,Le]);const t=e,y=we(),b=G();let n,a;const l=B(()=>({animation:!window.matchMedia("(prefers-reduced-motion: reduce)").matches,backgroundColor:"transparent",color:[y.primary,"#14b8a6","#f59e0b","#ec4899","#38bdf8"],textStyle:{color:y.dark?"#a7afc3":"#687085",fontFamily:"Inter, Microsoft YaHei, sans-serif"},tooltip:{trigger:"axis",confine:!0,renderMode:"richText"},legend:{type:"scroll",top:0,left:0,textStyle:{color:y.dark?"#c4ccdc":"#687085",fontSize:11}},grid:{left:48,right:14,top:52,bottom:62},xAxis:{type:"category",data:t.labels,axisLine:{lineStyle:{color:y.dark?"#333b4b":"#e5e7ee"}},axisTick:{show:!1},axisLabel:{hideOverlap:!0}},yAxis:{type:"value",splitLine:{lineStyle:{color:y.dark?"#2b3343":"#edf0f5"}},axisLabel:{formatter:_=>_>=1e4?`${_/1e4}万`:String(_)}},dataZoom:[{type:"inside"},{type:"slider",height:16,bottom:8,borderColor:"transparent"}],series:t.series.map(_=>t.kind==="bar"?{..._,type:"bar",barMaxWidth:28,itemStyle:{borderRadius:[4,4,0,0]}}:{..._,type:"line",smooth:!0,showSymbol:!1,lineStyle:{width:2.5}})}));function d(){b.value&&b.value.clientWidth&&(n??=Te(b.value,void 0,{renderer:"svg"}),n.setOption(l.value,{notMerge:!0}),n.resize())}function v(){n?.resize()}function $(){a||!b.value||(a=new ResizeObserver(()=>{n?v():d()}),a.observe(b.value),window.addEventListener("resize",v),ie(d))}function S(){a?.disconnect(),a=void 0,window.removeEventListener("resize",v),n?.dispose(),n=void 0}return me(l,()=>{ie(d)},{deep:!0}),ye($),Ce($),Se(S),be(S),(_,u)=>(i(),c("div",{ref_key:"host",ref:b,class:"chart-host",role:"img","aria-label":e.label,"data-chart":e.label},null,8,sr))}}),nr={class:"page reports-page"},cr={class:"filter-row"},dr={class:"record-sub"},ur={class:"metric-grid","aria-label":"运营摘要"},pr={class:"metric-card"},gr={class:"metric-card"},fr={class:"metric-card"},hr={class:"metric-detail"},vr={class:"metric-card"},mr={class:"metric-detail"},yr={class:"chart-grid"},br={class:"record-line"},_r={class:"record-sub"},xr={class:"record-line"},kr={class:"health-grid"},$r={class:"record-sub"},wr={class:"record-sub"},Cr={class:"record-sub"},Sr={class:"record-sub"},zr={key:0,class:"record-sub"},Fr=X({__name:"ReportsView",setup(e){const t=G(null),y=G([]),b=G(7),n=G(""),a=G(!1),l=G(""),d=G("");let v;const $=new AbortController,S=B(()=>[{label:"全公司",value:""},...y.value.map(h=>({label:h.name,value:h.id}))]),_=[{label:"近 7 天",value:7},{label:"近 30 天",value:30}];async function u(){v?.abort();const h=new AbortController;v=h,a.value=!0,l.value="";try{const o=new URLSearchParams({days:String(b.value)});n.value&&o.set("group_chat_id",n.value);const p=await le(`/api/reports/operations?${o}`,{signal:h.signal});h.signal.aborted||(t.value=p)}catch(o){h.signal.aborted||(l.value=ne(o))}finally{h.signal.aborted||(a.value=!1)}}const f=h=>t.value?.days.reduce((o,p)=>o+(p[h]??0),0)??0,g=B(()=>t.value?.days.map(h=>h.date.slice(5))||[]),s=B(()=>[["active","日活跃"],["chat","群发言"],["games","游戏"],["events","随机事件"],...t.value?.company?[["checkins","打卡"]]:[]]),I=B(()=>[["linked_joins","链接入群"],["attributed","识别邀请人"],["referral_payments","津贴到账"],...t.value?.company?[["new_employees","新入职"]]:[]]),W=[["issued","系统发放"],["recovered","系统回收"]],R=h=>h.map(([o,p])=>({name:p,data:t.value?.days.map(Z=>Z[o]??0)||[]})),q=B(()=>[{title:"北京时间",key:"date",width:120,fixed:"left"},...[...s.value,...I.value,["referral_coins","拉新津贴"],["event_signups","报名人次"],["event_qualified","达标人次"],["event_completions","领奖人次"],...t.value?.company?W:[]].map(([h,o])=>({key:h,title:o,width:110,render:p=>L(p[h])}))]),j=B(()=>Math.max(1,...t.value?.games.map(h=>h.players)||[])),F={dept_checkin:"打卡",dept_event:"演出",dept_game_host:"开局",dept_game_play:"游戏参与",dept_chat:"群聊",dept_referral:"拉新",dept_dark_market:"暗网成交",dept_submission:"投稿",dept_fine:"罚款抽成"},E={ready:"已登录",auth_required:"待验证",auth_in_progress:"验证中"},K={ready:"正常",captcha_required:"需要验证",unconfigured:"未配置"},ee=h=>h==null?"—":`${L(h)} 秒`;return me([b,n],u),ye(()=>{u(),le("/api/group-chats",{signal:$.signal}).then(h=>{y.value=h.items}).catch(h=>{$.signal.aborted||(d.value=ne(h))})}),be(()=>{v?.abort(),$.abort()}),(h,o)=>(i(),c("div",nr,[z(Be,{title:"运营报表",eyebrow:"WORKSPACE / REPORTS",description:"按北京时间汇总活跃、拉新、玩法与摸鱼币流向。"},{default:N(()=>[z(w(ae),{loading:a.value,onClick:u},{icon:N(()=>[z(w(Ae),{size:16})]),default:N(()=>[o[2]||(o[2]=O("刷新报表",-1))]),_:1},8,["loading"])]),_:1}),r("div",cr,[z(w(se),{value:n.value,"onUpdate:value":o[0]||(o[0]=p=>n.value=p),"aria-label":"统计范围",options:S.value,disabled:!!d.value},null,8,["value","options","disabled"]),z(w(se),{value:b.value,"onUpdate:value":o[1]||(o[1]=p=>b.value=p),"aria-label":"日期范围",options:_},null,8,["value"])]),d.value?(i(),C(w(J),{key:0,type:"warning"},{default:N(()=>[O("群聊范围读取失败："+x(d.value),1)]),_:1})):M("",!0),l.value?(i(),C(w(J),{key:1,type:"error",title:"报表读取失败"},{default:N(()=>[O(x(l.value),1),z(w(ae),{text:"",onClick:u},{default:N(()=>[...o[3]||(o[3]=[O("重新读取",-1)])]),_:1})]),_:1})):M("",!0),a.value?(i(),C(w(ze),{key:2,description:"正在读取报表"})):t.value&&!l.value?(i(),c(T,{key:3},[r("p",dr,x(t.value.days[0]?.date)+" 至 "+x(t.value.days.at(-1)?.date)+" · 更新于 "+x(w(je)(t.value.generated_at)),1),r("section",ur,[r("article",pr,[o[4]||(o[4]=r("div",{class:"metric-label"},"今日日活",-1)),r("strong",null,x(w(L)(t.value.days.at(-1)?.active)),1),o[5]||(o[5]=r("span",{class:"metric-detail"},"按员工去重 · 今日至当前",-1))]),r("article",gr,[o[6]||(o[6]=r("div",{class:"metric-label"},"链接入群",-1)),r("strong",null,x(w(L)(f("linked_joins"))),1),o[7]||(o[7]=r("span",{class:"metric-detail"},"所选日期内的邀请链接入群",-1))]),r("article",fr,[o[8]||(o[8]=r("div",{class:"metric-label"},"拉新津贴",-1)),r("strong",null,x(w(L)(f("referral_coins"))),1),r("span",hr,"摸鱼币 · "+x(f("referral_payments"))+" 笔",1)]),r("article",vr,[o[9]||(o[9]=r("div",{class:"metric-label"},"随机事件领奖率",-1)),r("strong",null,x(f("event_signups")?`${(100*f("event_completions")/f("event_signups")).toFixed(1)}%`:"—"),1),r("span",mr,x(f("event_signups"))+" 报名 · "+x(f("event_qualified"))+" 达标 · "+x(f("event_completions"))+" 领奖",1)])]),r("div",yr,[z(V,{class:"wide",title:"活跃趋势",description:"图例可切换系列，拖动底部滑块查看日期。"},{default:N(()=>[z(H,{label:"活跃趋势",labels:g.value,series:R(s.value)},null,8,["labels","series"])]),_:1}),z(V,{title:"入职与拉新"},{default:N(()=>[t.value.referral_coverage_gap?(i(),C(w(J),{key:0,type:"warning"},{default:N(()=>[...o[10]||(o[10]=[O("11 月 20–24 日链接入群记录可能不完整。",-1)])]),_:1})):M("",!0),z(H,{label:"入职与拉新",kind:"bar",labels:g.value,series:R(I.value)},null,8,["labels","series"])]),_:1}),z(V,{title:"游戏热度",description:"内置对局及已记录的第三方轮次。"},{default:N(()=>[t.value.games.length?(i(),C(H,{key:0,label:"游戏热度",kind:"bar",labels:t.value.games.map(p=>p.name),series:[{name:"参与人数",data:t.value.games.map(p=>p.players)},{name:"已完成",data:t.value.games.map(p=>p.completed)}]},null,8,["labels","series"])):(i(),C(w(re),{key:1,description:"这段时间没有已完成的游戏"})),(i(!0),c(T,null,oe(t.value.games,p=>(i(),c("div",{key:p.name,class:"ranking-row"},[r("div",br,[r("span",null,x(p.name),1),r("span",_r,x(p.players)+" 人 · "+x(p.completed)+" "+x(p.unit),1)]),z(w(de),{type:"line",percentage:100*p.players/j.value,"show-indicator":!1},null,8,["percentage"])]))),128))]),_:1}),t.value.company?(i(),C(V,{key:0,title:"摸鱼币流向",description:`净发放 ${w(L)(f("issued")-f("recovered"))} · 其他入账 ${w(L)(f("other_in"))} · 其他出账 ${w(L)(f("other_out"))}`},{default:N(()=>[z(H,{label:"摸鱼币流向",kind:"bar",labels:g.value,series:R(W)},null,8,["labels","series"])]),_:1},8,["description"])):M("",!0),t.value.company?(i(),C(V,{key:1,title:"部门津贴"},{default:N(()=>[t.value.allowances.length?M("",!0):(i(),C(w(re),{key:0,description:"这段时间没有津贴发放"})),(i(!0),c(T,null,oe(t.value.allowances,p=>(i(),c("div",{key:p.kind,class:"ranking-row"},[r("div",xr,[r("span",null,x(F[p.kind]||p.kind),1),r("strong",null,x(w(L)(p.amount))+" 摸鱼币",1)]),z(w(de),{type:"line",percentage:100*p.amount/Math.max(1,...t.value.allowances.map(Z=>Z.amount)),"show-indicator":!1},null,8,["percentage"])]))),128))]),_:1})):M("",!0),z(V,{class:"wide",title:"消息通道快照",description:"当前队列与近 24 小时失败统计。"},{default:N(()=>[z(H,{label:"消息通道快照",kind:"bar",labels:["待发送","发送中","近 24 小时失败"],series:[{name:"消息数",data:[t.value.health.pending,t.value.health.in_flight,t.value.health.failed_24h]}]},null,8,["series"]),r("div",kr,[r("div",$r,[o[11]||(o[11]=O("最久等待",-1)),r("strong",null,x(ee(t.value.health.oldest_wait_seconds)),1)]),r("div",wr,[o[12]||(o[12]=O("最近 Worker 心跳",-1)),r("strong",null,x(ee(t.value.health.heartbeat_age_seconds))+"前",1)]),r("div",Cr,[o[13]||(o[13]=O("浏览器登录",-1)),r("strong",null,x(E[t.value.health.worker_state]||"未知"),1)]),r("div",Sr,[o[14]||(o[14]=O("公司监听 / Bot 长消息",-1)),r("strong",null,x(t.value.health.listening==null?"未知":t.value.health.listening?"已开启":"已停止")+" / "+x(K[t.value.health.bot_delivery_state]||"待检测"),1)])])]),_:1})]),t.value.company?M("",!0):(i(),c("p",zr,"打卡、入职、第三方游戏与摸鱼币流水按公司统计，请选择全公司查看。")),z(V,{title:"逐日明细"},{default:N(()=>[z(w(Pe),{columns:q.value,data:[...t.value.days].reverse(),"scroll-x":120+(q.value.length-1)*110,pagination:{pageSize:10},size:"small",bordered:!1},null,8,["columns","data","scroll-x"])]),_:1})],64)):M("",!0)]))}});export{Fr as default};
