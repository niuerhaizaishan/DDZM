import{E as Q}from"./SectionCard.vue_vue_type_script_setup_true_lang-DzQvNdWs.js";import{a6 as o,a7 as u,a8 as c,ah as U,aO as X,aP as Y,d as R,a9 as B,o as l,f as d,$ as Z,D as rr,_ as or,ab as er,bn as tr,aq as lr,ad as dr,x as h,ae as p,k as ar,w as nr,g as b,F as v,q as f,t as k,i as C,n as z,R as $,h as sr,j as ir}from"./index-DrXTAABN.js";import{l as P,s as cr}from"./schema-BqHKDXKk.js";var br=o([u("table",`
 font-size: var(--n-font-size);
 font-variant-numeric: tabular-nums;
 line-height: var(--n-line-height);
 width: 100%;
 border-radius: var(--n-border-radius) var(--n-border-radius) 0 0;
 text-align: left;
 border-collapse: separate;
 border-spacing: 0;
 overflow: hidden;
 background-color: var(--n-td-color);
 border-color: var(--n-merged-border-color);
 transition:
 background-color .3s var(--n-bezier),
 border-color .3s var(--n-bezier),
 color .3s var(--n-bezier);
 --n-merged-border-color: var(--n-border-color);
 `,[o("th",`
 white-space: nowrap;
 transition:
 background-color .3s var(--n-bezier),
 border-color .3s var(--n-bezier),
 color .3s var(--n-bezier);
 text-align: inherit;
 padding: var(--n-th-padding);
 vertical-align: inherit;
 text-transform: none;
 border: 0px solid var(--n-merged-border-color);
 font-weight: var(--n-th-font-weight);
 color: var(--n-th-text-color);
 background-color: var(--n-th-color);
 border-bottom: 1px solid var(--n-merged-border-color);
 border-right: 1px solid var(--n-merged-border-color);
 `,[o("&:last-child",`
 border-right: 0px solid var(--n-merged-border-color);
 `)]),o("td",`
 transition:
 background-color .3s var(--n-bezier),
 border-color .3s var(--n-bezier),
 color .3s var(--n-bezier);
 padding: var(--n-td-padding);
 color: var(--n-td-text-color);
 background-color: var(--n-td-color);
 border: 0px solid var(--n-merged-border-color);
 border-right: 1px solid var(--n-merged-border-color);
 border-bottom: 1px solid var(--n-merged-border-color);
 `,[o("&:last-child",`
 border-right: 0px solid var(--n-merged-border-color);
 `)]),c("bordered",`
 border: 1px solid var(--n-merged-border-color);
 border-radius: var(--n-border-radius);
 `,[o("tr",[o("&:last-child",[o("td",`
 border-bottom: 0 solid var(--n-merged-border-color);
 `)])])]),c("single-line",[o("th",`
 border-right: 0px solid var(--n-merged-border-color);
 `),o("td",`
 border-right: 0px solid var(--n-merged-border-color);
 `)]),c("single-column",[o("tr",[o("&:not(:last-child)",[o("td",`
 border-bottom: 0px solid var(--n-merged-border-color);
 `)])])]),c("striped",[o("tr:nth-of-type(even)",[o("td","background-color: var(--n-td-color-striped)")])]),U("bottom-bordered",[o("tr",[o("&:last-child",[o("td",`
 border-bottom: 0px solid var(--n-merged-border-color);
 `)])])])]),X(u("table",`
 background-color: var(--n-td-color-modal);
 --n-merged-border-color: var(--n-border-color-modal);
 `,[o("th",`
 background-color: var(--n-th-color-modal);
 `),o("td",`
 background-color: var(--n-td-color-modal);
 `)])),Y(u("table",`
 background-color: var(--n-td-color-popover);
 --n-merged-border-color: var(--n-border-color-popover);
 `,[o("th",`
 background-color: var(--n-th-color-popover);
 `),o("td",`
 background-color: var(--n-td-color-popover);
 `)]))]);const gr={...B.props,bordered:{type:Boolean,default:!0},bottomBordered:{type:Boolean,default:!0},singleLine:{type:Boolean,default:!0},striped:Boolean,singleColumn:Boolean,size:String};var mr=R({name:"Table",props:gr,setup(e){const{mergedClsPrefixRef:a,inlineThemeDisabled:n,mergedRtlRef:r,mergedComponentPropsRef:s}=er(e),t=h(()=>e.size||s?.value?.Table?.size||"medium"),g=B("Table","-table",br,tr,e,a),i=lr("Table",r,a),x=h(()=>{const m=t.value,{self:{borderColor:S,tdColor:T,tdColorModal:w,tdColorPopover:_,thColor:V,thColorModal:E,thColorPopover:M,thTextColor:N,tdTextColor:j,borderRadius:L,thFontWeight:D,lineHeight:F,borderColorModal:O,borderColorPopover:q,tdColorStriped:A,tdColorStripedModal:H,tdColorStripedPopover:I,[p("fontSize",m)]:K,[p("tdPadding",m)]:W,[p("thPadding",m)]:G},common:{cubicBezierEaseInOut:J}}=g.value;return{"--n-bezier":J,"--n-td-color":T,"--n-td-color-modal":w,"--n-td-color-popover":_,"--n-td-text-color":j,"--n-border-color":S,"--n-border-color-modal":O,"--n-border-color-popover":q,"--n-border-radius":L,"--n-font-size":K,"--n-th-color":V,"--n-th-color-modal":E,"--n-th-color-popover":M,"--n-th-font-weight":D,"--n-th-text-color":N,"--n-line-height":F,"--n-td-padding":W,"--n-th-padding":G,"--n-td-color-striped":A,"--n-td-color-striped-modal":H,"--n-td-color-striped-popover":I}}),y=n?dr("table",h(()=>t.value[0]),x,e):void 0;return{rtlEnabled:i,mergedClsPrefix:a,cssVars:n?void 0:x,themeClass:y?.themeClass,onRender:y?.onRender}},render(){const{mergedClsPrefix:e}=this;return this.onRender?.(),l(),d("table",{class:or([`${e}-table`,this.themeClass,{[`${e}-table--rtl`]:this.rtlEnabled,[`${e}-table--bottom-bordered`]:this.bottomBordered,[`${e}-table--bordered`]:this.bordered,[`${e}-table--single-line`]:this.singleLine,[`${e}-table--single-column`]:this.singleColumn,[`${e}-table--striped`]:this.striped}]),style:rr(this.cssVars)},[Z(()=>this.$slots.default?.())],6)}});const ur=["aria-label"],hr={key:0},pr={key:0},vr={class:"action-row"},yr=R({__name:"RecordsTable",props:{rows:{},columns:{},label:{}},setup(e){const a=r=>typeof r=="string"?r:r.key;function n(r){return r==null||r===""?"—":typeof r=="boolean"?r?"是":"否":Array.isArray(r)?r.map(n).join("、"):typeof r=="object"?Object.entries(r).map(([s,t])=>`${P[s]||s}：${n(t)}`).join("；"):typeof r=="string"?cr(r):String(r)}return(r,s)=>e.rows.length?(l(),d("div",{key:0,class:"table-scroll",role:"region","aria-label":e.label||"数据列表",tabindex:"0"},[ar(C(mr),{"single-line":!1},{default:nr(()=>[b("thead",null,[b("tr",null,[(l(!0),d(v,null,f(e.columns,t=>(l(),d("th",{key:a(t)},k(typeof t=="string"?C(P)[t]||t:t.label),1))),128)),r.$slots.actions?(l(),d("th",hr,"操作")):z("",!0)])]),b("tbody",null,[(l(!0),d(v,null,f(e.rows,(t,g)=>(l(),d("tr",{key:String(t.id??t.command??g)},[(l(!0),d(v,null,f(e.columns,i=>(l(),d("td",{key:a(i)},[$(r.$slots,a(i),{row:t},()=>[sr(k(n(t[a(i)])),1)])]))),128)),r.$slots.actions?(l(),d("td",pr,[b("div",vr,[$(r.$slots,"actions",{row:t})])])):z("",!0)]))),128))])]),_:3})],8,ur)):(l(),ir(C(Q),{key:1,description:"暂无记录"}))}});export{yr as _};
