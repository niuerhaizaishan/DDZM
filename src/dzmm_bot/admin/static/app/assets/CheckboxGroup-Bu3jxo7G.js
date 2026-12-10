import{an as E,g as $,a6 as f,a7 as r,a8 as T,ag as w,aN as me,aO as xe,aP as ge,d as O,a9 as W,ao as pe,o as S,f as F,$ as _,_ as R,k as ye,aE as Ce,aB as we,D as ze,ai as Re,ab as q,r as K,ak as Se,aj as Y,aq as Te,ad as _e,aS as Fe,x as P,am as t,bF as $e,ae as G,al as V,af as Be,F as L,j as De,as as Ae}from"./index-AmZBRixi.js";import{u as J}from"./Input-toiGdOdf.js";var Me=()=>(()=>{const e=E("75be776d8875fa17");return e[0]||(e[0]=$("svg",{viewBox:"0 0 64 64",class:"check-icon"},[$("path",{d:"M50.42,16.76L22.34,39.45l-8.1-11.46c-1.12-1.58-3.3-1.96-4.88-0.84c-1.58,1.12-1.95,3.3-0.84,4.88l10.26,14.51  c0.56,0.79,1.42,1.31,2.38,1.45c0.16,0.02,0.32,0.03,0.48,0.03c0.8,0,1.57-0.27,2.2-0.78l30.99-25.03c1.5-1.21,1.74-3.42,0.52-4.92  C54.13,15.78,51.93,15.55,50.42,16.76z"})],-1))})(),Ie=()=>(()=>{const e=E("c6eed899356c8404");return e[0]||(e[0]=$("svg",{viewBox:"0 0 100 100",class:"line-icon"},[$("path",{d:"M80.2,55.5H21.4c-2.8,0-5.1-2.5-5.1-5.5l0,0c0-3,2.3-5.5,5.1-5.5h58.7c2.8,0,5.1,2.5,5.1,5.5l0,0C85.2,53.1,82.9,55.5,80.2,55.5z"})],-1))})(),Pe=f([r("checkbox",`
 font-size: var(--n-font-size);
 outline: none;
 cursor: pointer;
 display: inline-flex;
 flex-wrap: nowrap;
 align-items: flex-start;
 word-break: break-word;
 line-height: var(--n-size);
 --n-merged-color-table: var(--n-color-table);
 `,[T("show-label","line-height: var(--n-label-line-height);"),f("&:hover",[r("checkbox-box",[w("border","border: var(--n-border-checked);")])]),f("&:focus:not(:active)",[r("checkbox-box",[w("border",`
 border: var(--n-border-focus);
 box-shadow: var(--n-box-shadow-focus);
 `)])]),T("inside-table",[r("checkbox-box",`
 background-color: var(--n-merged-color-table);
 `)]),T("checked",[r("checkbox-box",`
 background-color: var(--n-color-checked);
 `,[r("checkbox-icon",[f(".check-icon",`
 opacity: 1;
 transform: scale(1);
 `)])])]),T("indeterminate",[r("checkbox-box",[r("checkbox-icon",[f(".check-icon",`
 opacity: 0;
 transform: scale(.5);
 `),f(".line-icon",`
 opacity: 1;
 transform: scale(1);
 `)])])]),T("checked, indeterminate",[f("&:focus:not(:active)",[r("checkbox-box",[w("border",`
 border: var(--n-border-checked);
 box-shadow: var(--n-box-shadow-focus);
 `)])]),r("checkbox-box",`
 background-color: var(--n-color-checked);
 border-left: 0;
 border-top: 0;
 `,[w("border",{border:"var(--n-border-checked)"})])]),T("disabled",{cursor:"not-allowed"},[T("checked",[r("checkbox-box",`
 background-color: var(--n-color-disabled-checked);
 `,[w("border",{border:"var(--n-border-disabled-checked)"}),r("checkbox-icon",[f(".check-icon, .line-icon",{fill:"var(--n-check-mark-color-disabled-checked)"})])])]),r("checkbox-box",`
 background-color: var(--n-color-disabled);
 `,[w("border",`
 border: var(--n-border-disabled);
 `),r("checkbox-icon",[f(".check-icon, .line-icon",`
 fill: var(--n-check-mark-color-disabled);
 `)])]),w("label",`
 color: var(--n-text-color-disabled);
 `)]),r("checkbox-box-wrapper",`
 position: relative;
 width: var(--n-size);
 flex-shrink: 0;
 flex-grow: 0;
 user-select: none;
 -webkit-user-select: none;
 `),r("checkbox-box",`
 position: absolute;
 left: 0;
 top: 50%;
 transform: translateY(-50%);
 height: var(--n-size);
 width: var(--n-size);
 display: inline-block;
 box-sizing: border-box;
 border-radius: var(--n-border-radius);
 background-color: var(--n-color);
 transition: background-color 0.3s var(--n-bezier);
 `,[w("border",`
 transition:
 border-color .3s var(--n-bezier),
 box-shadow .3s var(--n-bezier);
 border-radius: inherit;
 position: absolute;
 left: 0;
 right: 0;
 top: 0;
 bottom: 0;
 border: var(--n-border);
 `),r("checkbox-icon",`
 display: flex;
 align-items: center;
 justify-content: center;
 position: absolute;
 left: 1px;
 right: 1px;
 top: 1px;
 bottom: 1px;
 `,[f(".check-icon, .line-icon",`
 width: 100%;
 fill: var(--n-check-mark-color);
 opacity: 0;
 transform: scale(0.5);
 transform-origin: center;
 transition:
 fill 0.3s var(--n-bezier),
 transform 0.3s var(--n-bezier),
 opacity 0.3s var(--n-bezier),
 border-color 0.3s var(--n-bezier);
 `),me({left:"1px",top:"1px"})])]),w("label",`
 color: var(--n-text-color);
 transition: color .3s var(--n-bezier);
 user-select: none;
 -webkit-user-select: none;
 padding: var(--n-label-padding);
 font-weight: var(--n-label-font-weight);
 `,[f("&:empty",{display:"none"})])]),xe(r("checkbox",`
 --n-merged-color-table: var(--n-color-table-modal);
 `)),ge(r("checkbox",`
 --n-merged-color-table: var(--n-color-table-popover);
 `))]);const Ne=["id"],Ue=["tabindex","aria-checked","aria-labelledby","onKeyup","onKeydown","onClick"],Ke={...W.props,size:String,checked:{type:[Boolean,String,Number],default:void 0},defaultChecked:{type:[Boolean,String,Number],default:!1},value:[String,Number],disabled:{type:Boolean,default:void 0},indeterminate:Boolean,label:String,focusable:{type:Boolean,default:!0},checkedValue:{type:[Boolean,String,Number],default:!0},uncheckedValue:{type:[Boolean,String,Number],default:!1},"onUpdate:checked":[Function,Array],onUpdateChecked:[Function,Array],privateInsideTable:Boolean,onChange:[Function,Array]};var Ve=O({name:"Checkbox",props:Ke,setup(e){const n=Re(Q,null),u=K(null),{mergedClsPrefixRef:b,inlineThemeDisabled:p,mergedRtlRef:y,mergedComponentPropsRef:B}=q(e),h=K(e.defaultChecked),c=V(e,"checked"),M=J(c,h),C=Se(()=>{if(n){const o=n.valueSetRef.value;return o&&e.value!==void 0?o.has(e.value):!1}else return M.value===e.checkedValue}),z=Y(e,{mergedSize(o){const{size:x}=e;if(x!==void 0)return x;if(n){const{value:s}=n.mergedSizeRef;if(s!==void 0)return s}if(o){const{mergedSize:s}=o;if(s!==void 0)return s.value}const g=B?.value?.Checkbox?.size;return g||"medium"},mergedDisabled(o){const{disabled:x}=e;if(x!==void 0)return x;if(n){if(n.disabledRef.value)return!0;const{maxRef:{value:g},checkedCountRef:s}=n;if(g!==void 0&&s.value>=g&&!C.value)return!0;const{minRef:{value:D}}=n;if(D!==void 0&&s.value<=D&&C.value)return!0}return o?o.disabled.value:!1}}),{mergedDisabledRef:a,mergedSizeRef:k}=z,l=W("Checkbox","-checkbox",Pe,$e,e,b);function i(o){if(n&&e.value!==void 0)n.toggleCheckbox(!C.value,e.value);else{const{onChange:x,"onUpdate:checked":g,onUpdateChecked:s}=e,{nTriggerFormInput:D,nTriggerFormChange:U}=z,A=C.value?e.uncheckedValue:e.checkedValue;g&&t(g,A,o),s&&t(s,A,o),x&&t(x,A,o),D(),U(),h.value=A}}function v(o){a.value||i(o)}function m(o){if(!a.value)switch(o.key){case" ":case"Enter":i(o)}}function d(o){o.key===" "&&o.preventDefault()}const I={focus:()=>{u.value?.focus()},blur:()=>{u.value?.blur()}},N=Te("Checkbox",y,b),j=P(()=>{const{value:o}=k,{common:{cubicBezierEaseInOut:x},self:{borderRadius:g,color:s,colorChecked:D,colorDisabled:U,colorTableHeader:A,colorTableHeaderModal:X,colorTableHeaderPopover:Z,checkMarkColor:ee,checkMarkColorDisabled:oe,border:ae,borderFocus:re,borderDisabled:ne,borderChecked:ce,boxShadowFocus:le,textColor:te,textColorDisabled:ie,checkMarkColorDisabledChecked:de,colorDisabledChecked:se,borderDisabledChecked:be,labelPadding:ue,labelLineHeight:he,labelFontWeight:fe,[G("fontSize",o)]:ke,[G("size",o)]:ve}}=l.value;return{"--n-label-line-height":he,"--n-label-font-weight":fe,"--n-size":ve,"--n-bezier":x,"--n-border-radius":g,"--n-border":ae,"--n-border-checked":ce,"--n-border-focus":re,"--n-border-disabled":ne,"--n-border-disabled-checked":be,"--n-box-shadow-focus":le,"--n-color":s,"--n-color-checked":D,"--n-color-table":A,"--n-color-table-modal":X,"--n-color-table-popover":Z,"--n-color-disabled":U,"--n-color-disabled-checked":se,"--n-text-color":te,"--n-text-color-disabled":ie,"--n-check-mark-color":ee,"--n-check-mark-color-disabled":oe,"--n-check-mark-color-disabled-checked":de,"--n-font-size":ke,"--n-label-padding":ue}}),H=p?_e("checkbox",P(()=>k.value[0]),j,e):void 0;return Object.assign(z,I,{rtlEnabled:N,selfRef:u,mergedClsPrefix:b,mergedDisabled:a,renderedChecked:C,mergedTheme:l,labelId:Fe(),handleClick:v,handleKeyUp:m,handleKeyDown:d,cssVars:p?void 0:j,themeClass:H?.themeClass,onRender:H?.onRender})},render(){const{$slots:e,renderedChecked:n,mergedDisabled:u,indeterminate:b,privateInsideTable:p,cssVars:y,labelId:B,label:h,mergedClsPrefix:c,focusable:M,handleKeyUp:C,handleKeyDown:z,handleClick:a}=this;this.onRender?.();const k=pe(e.default,l=>h||l?(S(),F("span",{key:1,class:R(`${c}-checkbox__label`),id:B},[_(()=>h||l)],10,Ne)):null);return(()=>{const l=E("70be6e74cd27cb50");return S(),F("div",{ref:"selfRef",class:R([`${c}-checkbox`,this.themeClass,this.rtlEnabled&&`${c}-checkbox--rtl`,n&&`${c}-checkbox--checked`,u&&`${c}-checkbox--disabled`,b&&`${c}-checkbox--indeterminate`,p&&`${c}-checkbox--inside-table`,k&&`${c}-checkbox--show-label`]),tabindex:u||!M?void 0:0,role:"checkbox","aria-checked":b?"mixed":n,"aria-labelledby":B,style:ze(y),onKeyup:C,onKeydown:z,onClick:a,onMousedown:l[0]||(l[0]=()=>{we("selectstart",window,i=>{i.preventDefault()},{once:!0})})},[$("div",{class:R(`${c}-checkbox-box-wrapper`)},[l[1]||(l[1]=_(" ",-1)),$("div",{class:R(`${c}-checkbox-box`)},[ye(Ce,null,{default:()=>this.indeterminate?(S(),F("div",{key:"indeterminate",class:R(`${c}-checkbox-icon`)},[_(()=>Ie())],2)):(S(),F("div",{key:"check",class:R(`${c}-checkbox-icon`)},[_(()=>Me())],2))},1024),$("div",{class:R(`${c}-checkbox-box__border`)},null,2)],2)],2),_(()=>k)],46,Ue)})()}});const Q=Be("n-checkbox-group"),Ee={min:Number,max:Number,size:String,options:Array,labelField:{type:String,default:"label"},valueField:{type:String,default:"value"},value:Array,defaultValue:{type:Array,default:null},disabled:{type:Boolean,default:void 0},"onUpdate:value":[Function,Array],onUpdateValue:[Function,Array],onChange:[Function,Array]};var Ge=O({name:"CheckboxGroup",props:Ee,setup(e){const{mergedClsPrefixRef:n}=q(e),u=Y(e),{mergedSizeRef:b,mergedDisabledRef:p}=u,y=K(e.defaultValue),B=P(()=>e.value),h=J(B,y),c=P(()=>h.value?.length||0),M=P(()=>Array.isArray(h.value)?new Set(h.value):new Set);function C(z,a){const{nTriggerFormInput:k,nTriggerFormChange:l}=u,{onChange:i,"onUpdate:value":v,onUpdateValue:m}=e;if(Array.isArray(h.value)){const d=Array.from(h.value),I=d.findIndex(N=>N===a);z?~I||(d.push(a),m&&t(m,d,{actionType:"check",value:a}),v&&t(v,d,{actionType:"check",value:a}),k(),l(),y.value=d,i&&t(i,d)):~I&&(d.splice(I,1),m&&t(m,d,{actionType:"uncheck",value:a}),v&&t(v,d,{actionType:"uncheck",value:a}),i&&t(i,d),y.value=d,k(),l())}else z?(m&&t(m,[a],{actionType:"check",value:a}),v&&t(v,[a],{actionType:"check",value:a}),i&&t(i,[a]),y.value=[a],k(),l()):(m&&t(m,[],{actionType:"uncheck",value:a}),v&&t(v,[],{actionType:"uncheck",value:a}),i&&t(i,[]),y.value=[],k(),l())}return Ae(Q,{checkedCountRef:c,maxRef:V(e,"max"),minRef:V(e,"min"),valueSetRef:M,disabledRef:p,mergedSizeRef:b,toggleCheckbox:C}),{mergedClsPrefix:n}},render(){const{options:e,labelField:n,valueField:u}=this.$props;return S(),F("div",{class:R(`${this.mergedClsPrefix}-checkbox-group`),role:"group"},[e?(S(),F(L,{key:0},[_(()=>e.map(b=>{const p=b[u];return S(),De(Ve,{key:p,value:p,disabled:b.disabled,label:b[n]},null,8,["value","disabled","label"])}))],64)):(S(),F(L,{key:1},[_(()=>this.$slots.default?.())],64))],2)}});export{Ve as C,Ge as a};
