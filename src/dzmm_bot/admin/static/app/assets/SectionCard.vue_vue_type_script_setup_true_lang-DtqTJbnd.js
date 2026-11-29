import{d as E,an as ke,g as I,a7 as ee,ag as f,a6 as B,a9 as M,o as i,f as g,_ as m,F as Z,$ as u,j as K,a5 as xe,D as q,ab as oe,ad as re,x as z,cq as ye,ae as h,bC as ze,cr as Ie,bH as r,a8 as y,ah as H,ao as J,bf as Pe,aq as Se,r as _e,am as $e,bj as Be,cs as Q,as as Re,al as He,af as Ee,t as X,n as Me,R as Y}from"./index-CS2evLq_.js";import{u as we}from"./use-locale-CJVUi0no.js";var Te=E({name:"Empty",render(){return(()=>{const e=ke("15c1a247ae156450");return e[0]||(e[0]=I("svg",{viewBox:"0 0 28 28",fill:"none",xmlns:"http://www.w3.org/2000/svg"},[I("path",{d:"M26 7.5C26 11.0899 23.0899 14 19.5 14C15.9101 14 13 11.0899 13 7.5C13 3.91015 15.9101 1 19.5 1C23.0899 1 26 3.91015 26 7.5ZM16.8536 4.14645C16.6583 3.95118 16.3417 3.95118 16.1464 4.14645C15.9512 4.34171 15.9512 4.65829 16.1464 4.85355L18.7929 7.5L16.1464 10.1464C15.9512 10.3417 15.9512 10.6583 16.1464 10.8536C16.3417 11.0488 16.6583 11.0488 16.8536 10.8536L19.5 8.20711L22.1464 10.8536C22.3417 11.0488 22.6583 11.0488 22.8536 10.8536C23.0488 10.6583 23.0488 10.3417 22.8536 10.1464L20.2071 7.5L22.8536 4.85355C23.0488 4.65829 23.0488 4.34171 22.8536 4.14645C22.6583 3.95118 22.3417 3.95118 22.1464 4.14645L19.5 6.79289L16.8536 4.14645Z",fill:"currentColor"}),I("path",{d:"M25 22.75V12.5991C24.5572 13.0765 24.053 13.4961 23.5 13.8454V16H17.5L17.3982 16.0068C17.0322 16.0565 16.75 16.3703 16.75 16.75C16.75 18.2688 15.5188 19.5 14 19.5C12.4812 19.5 11.25 18.2688 11.25 16.75L11.2432 16.6482C11.1935 16.2822 10.8797 16 10.5 16H4.5V7.25C4.5 6.2835 5.2835 5.5 6.25 5.5H12.2696C12.4146 4.97463 12.6153 4.47237 12.865 4H6.25C4.45507 4 3 5.45507 3 7.25V22.75C3 24.5449 4.45507 26 6.25 26H21.75C23.5449 26 25 24.5449 25 22.75ZM4.5 22.75V17.5H9.81597L9.85751 17.7041C10.2905 19.5919 11.9808 21 14 21L14.215 20.9947C16.2095 20.8953 17.842 19.4209 18.184 17.5H23.5V22.75C23.5 23.7165 22.7165 24.5 21.75 24.5H6.25C5.2835 24.5 4.5 23.7165 4.5 22.75Z",fill:"currentColor"})],-1))})()}}),Le=ee("empty",`
 display: flex;
 flex-direction: column;
 align-items: center;
 font-size: var(--n-font-size);
`,[f("icon",`
 width: var(--n-icon-size);
 height: var(--n-icon-size);
 font-size: var(--n-icon-size);
 line-height: var(--n-icon-size);
 color: var(--n-icon-color);
 transition:
 color .3s var(--n-bezier);
 `,[B("+",[f("description",`
 margin-top: 8px;
 `)])]),f("description",`
 transition: color .3s var(--n-bezier);
 color: var(--n-text-color);
 `),f("extra",`
 text-align: center;
 transition: color .3s var(--n-bezier);
 margin-top: 12px;
 color: var(--n-extra-text-color);
 `)]);const Ve={...M.props,description:String,showDescription:{type:Boolean,default:!0},showIcon:{type:Boolean,default:!0},size:{type:String,default:"medium"},renderIcon:Function};var Qe=E({name:"Empty",props:Ve,slots:Object,setup(e){const{mergedClsPrefixRef:l,inlineThemeDisabled:C,mergedComponentPropsRef:p}=oe(e),n=M("Empty","-empty",Le,ye,e,l),{localeRef:d}=we("Empty"),t=z(()=>e.description??p?.value?.Empty?.description),a=z(()=>p?.value?.Empty?.renderIcon||(()=>(i(),K(Te)))),c=z(()=>{const{size:k}=e,{common:{cubicBezierEaseInOut:P},self:{[h("iconSize",k)]:$,[h("fontSize",k)]:S,textColor:_,iconColor:o,extraTextColor:s}}=n.value;return{"--n-icon-size":$,"--n-font-size":S,"--n-bezier":P,"--n-text-color":_,"--n-icon-color":o,"--n-extra-text-color":s}}),v=C?re("empty",z(()=>{let k="";const{size:P}=e;return k+=P[0],k}),c,e):void 0;return{mergedClsPrefix:l,mergedRenderIcon:a,localizedDescription:z(()=>t.value||d.value.description),cssVars:C?void 0:c,themeClass:v?.themeClass,onRender:v?.onRender}},render(){const{$slots:e,mergedClsPrefix:l,onRender:C}=this;return C?.(),i(),g("div",{class:m([`${l}-empty`,this.themeClass]),style:q(this.cssVars)},[this.showIcon?(i(),g("div",{key:0,class:m(`${l}-empty__icon`)},[e.icon?(i(),g(Z,{key:0},[u(()=>e.icon())],64)):(i(),K(xe,{key:1,clsPrefix:l},{default:this.mergedRenderIcon},1032,["clsPrefix"]))],2)):u(()=>null),this.showDescription?(i(),g("div",{key:2,class:m(`${l}-empty__description`)},[e.default?(i(),g(Z,{key:0},[u(()=>e.default())],64)):(i(),g(Z,{key:1},[u(()=>this.localizedDescription)],64))],2)):u(()=>null),e.extra?(i(),g("div",{key:4,class:m(`${l}-empty__extra`)},[u(()=>e.extra())],2)):u(()=>null)],6)}});function De(e){const{textColor2:l,primaryColorHover:C,primaryColorPressed:p,primaryColor:n,infoColor:d,successColor:t,warningColor:a,errorColor:c,baseColor:v,borderColor:k,opacityDisabled:P,tagColor:$,closeIconColor:S,closeIconColorHover:_,closeIconColorPressed:o,borderRadiusSmall:s,fontSizeMini:x,fontSizeTiny:b,fontSizeSmall:w,fontSizeMedium:T,heightMini:L,heightTiny:V,heightSmall:D,heightMedium:W,closeColorHover:F,closeColorPressed:j,buttonColor2Hover:N,buttonColor2Pressed:O,fontWeightStrong:U}=e;return{...Ie,closeBorderRadius:s,heightTiny:L,heightSmall:V,heightMedium:D,heightLarge:W,borderRadius:s,opacityDisabled:P,fontSizeTiny:x,fontSizeSmall:b,fontSizeMedium:w,fontSizeLarge:T,fontWeightStrong:U,textColorCheckable:l,textColorHoverCheckable:l,textColorPressedCheckable:l,textColorChecked:v,colorCheckable:"#0000",colorHoverCheckable:N,colorPressedCheckable:O,colorChecked:n,colorCheckedHover:C,colorCheckedPressed:p,border:`1px solid ${k}`,textColor:l,color:$,colorBordered:"rgb(250, 250, 252)",closeIconColor:S,closeIconColorHover:_,closeIconColorPressed:o,closeColorHover:F,closeColorPressed:j,borderPrimary:`1px solid ${r(n,{alpha:.3})}`,textColorPrimary:n,colorPrimary:r(n,{alpha:.12}),colorBorderedPrimary:r(n,{alpha:.1}),closeIconColorPrimary:n,closeIconColorHoverPrimary:n,closeIconColorPressedPrimary:n,closeColorHoverPrimary:r(n,{alpha:.12}),closeColorPressedPrimary:r(n,{alpha:.18}),borderInfo:`1px solid ${r(d,{alpha:.3})}`,textColorInfo:d,colorInfo:r(d,{alpha:.12}),colorBorderedInfo:r(d,{alpha:.1}),closeIconColorInfo:d,closeIconColorHoverInfo:d,closeIconColorPressedInfo:d,closeColorHoverInfo:r(d,{alpha:.12}),closeColorPressedInfo:r(d,{alpha:.18}),borderSuccess:`1px solid ${r(t,{alpha:.3})}`,textColorSuccess:t,colorSuccess:r(t,{alpha:.12}),colorBorderedSuccess:r(t,{alpha:.1}),closeIconColorSuccess:t,closeIconColorHoverSuccess:t,closeIconColorPressedSuccess:t,closeColorHoverSuccess:r(t,{alpha:.12}),closeColorPressedSuccess:r(t,{alpha:.18}),borderWarning:`1px solid ${r(a,{alpha:.35})}`,textColorWarning:a,colorWarning:r(a,{alpha:.15}),colorBorderedWarning:r(a,{alpha:.12}),closeIconColorWarning:a,closeIconColorHoverWarning:a,closeIconColorPressedWarning:a,closeColorHoverWarning:r(a,{alpha:.12}),closeColorPressedWarning:r(a,{alpha:.18}),borderError:`1px solid ${r(c,{alpha:.23})}`,textColorError:c,colorError:r(c,{alpha:.1}),colorBorderedError:r(c,{alpha:.08}),closeIconColorError:c,closeIconColorHoverError:c,closeIconColorPressedError:c,closeColorHoverError:r(c,{alpha:.12}),closeColorPressedError:r(c,{alpha:.18})}}const We={common:ze,self:De};var Fe={color:Object,type:{type:String,default:"default"},round:Boolean,size:String,closable:Boolean,disabled:{type:Boolean,default:void 0}},je=ee("tag",`
 --n-close-margin: var(--n-close-margin-top) var(--n-close-margin-right) var(--n-close-margin-bottom) var(--n-close-margin-left);
 white-space: nowrap;
 position: relative;
 box-sizing: border-box;
 cursor: default;
 display: inline-flex;
 align-items: center;
 flex-wrap: nowrap;
 padding: var(--n-padding);
 border-radius: var(--n-border-radius);
 color: var(--n-text-color);
 background-color: var(--n-color);
 transition: 
 border-color .3s var(--n-bezier),
 background-color .3s var(--n-bezier),
 color .3s var(--n-bezier),
 box-shadow .3s var(--n-bezier),
 opacity .3s var(--n-bezier);
 line-height: 1;
 height: var(--n-height);
 font-size: var(--n-font-size);
`,[y("strong",`
 font-weight: var(--n-font-weight-strong);
 `),f("border",`
 pointer-events: none;
 position: absolute;
 left: 0;
 right: 0;
 top: 0;
 bottom: 0;
 border-radius: inherit;
 border: var(--n-border);
 transition: border-color .3s var(--n-bezier);
 `),f("icon",`
 display: flex;
 margin: 0 4px 0 0;
 color: var(--n-text-color);
 transition: color .3s var(--n-bezier);
 font-size: var(--n-avatar-size-override);
 `),f("avatar",`
 display: flex;
 margin: 0 6px 0 0;
 `),f("close",`
 margin: var(--n-close-margin);
 transition:
 background-color .3s var(--n-bezier),
 color .3s var(--n-bezier);
 `),y("round",`
 padding: 0 calc(var(--n-height) / 3);
 border-radius: calc(var(--n-height) / 2);
 `,[f("icon",`
 margin: 0 4px 0 calc((var(--n-height) - 8px) / -2);
 `),f("avatar",`
 margin: 0 6px 0 calc((var(--n-height) - 8px) / -2);
 `),y("closable",`
 padding: 0 calc(var(--n-height) / 4) 0 calc(var(--n-height) / 3);
 `)]),y("icon, avatar",[y("round",`
 padding: 0 calc(var(--n-height) / 3) 0 calc(var(--n-height) / 2);
 `)]),y("disabled",`
 cursor: not-allowed !important;
 opacity: var(--n-opacity-disabled);
 `),y("checkable",`
 cursor: pointer;
 box-shadow: none;
 color: var(--n-text-color-checkable);
 background-color: var(--n-color-checkable);
 `,[H("disabled",[B("&:hover","background-color: var(--n-color-hover-checkable);",[H("checked","color: var(--n-text-color-hover-checkable);")]),B("&:active","background-color: var(--n-color-pressed-checkable);",[H("checked","color: var(--n-text-color-pressed-checkable);")])]),y("checked",`
 color: var(--n-text-color-checked);
 background-color: var(--n-color-checked);
 `,[H("disabled",[B("&:hover","background-color: var(--n-color-checked-hover);"),B("&:active","background-color: var(--n-color-checked-pressed);")])])])]);const Ne=["onClick","onMouseenter","onMouseleave"],Oe={...M.props,...Fe,bordered:{type:Boolean,default:void 0},checked:Boolean,checkable:Boolean,strong:Boolean,triggerClickOnClose:Boolean,onClose:[Array,Function],onMouseenter:Function,onMouseleave:Function,"onUpdate:checked":Function,onUpdateChecked:Function,internalCloseFocusable:{type:Boolean,default:!0},internalCloseIsButtonTag:{type:Boolean,default:!0},onCheckedChange:Function},Ue=Ee("n-tag");var Xe=E({name:"Tag",props:Oe,slots:Object,setup(e){const l=_e(null),{mergedBorderedRef:C,mergedClsPrefixRef:p,inlineThemeDisabled:n,mergedRtlRef:d,mergedComponentPropsRef:t}=oe(e),a=z(()=>e.size||t?.value?.Tag?.size||"medium"),c=M("Tag","-tag",je,We,e,p);Re(Ue,{roundRef:He(e,"round")});function v(){if(!e.disabled&&e.checkable){const{checked:o,onCheckedChange:s,onUpdateChecked:x,"onUpdate:checked":b}=e;x&&x(!o),b&&b(!o),s&&s(!o)}}function k(o){if(e.triggerClickOnClose||o.stopPropagation(),!e.disabled){const{onClose:s}=e;s&&$e(s,o)}}const P={setTextContent(o){const{value:s}=l;s&&(s.textContent=o)}},$=Se("Tag",d,p),S=z(()=>{const{type:o,color:{color:s,textColor:x}={}}=e,b=a.value,{common:{cubicBezierEaseInOut:w},self:{padding:T,closeMargin:L,borderRadius:V,opacityDisabled:D,textColorCheckable:W,textColorHoverCheckable:F,textColorPressedCheckable:j,textColorChecked:N,colorCheckable:O,colorHoverCheckable:U,colorPressedCheckable:le,colorChecked:ne,colorCheckedHover:ae,colorCheckedPressed:ce,closeBorderRadius:se,fontWeightStrong:te,[h("colorBordered",o)]:ie,[h("closeSize",b)]:de,[h("closeIconSize",b)]:he,[h("fontSize",b)]:Ce,[h("height",b)]:A,[h("color",o)]:ge,[h("textColor",o)]:ue,[h("border",o)]:ve,[h("closeIconColor",o)]:G,[h("closeIconColorHover",o)]:be,[h("closeIconColorPressed",o)]:pe,[h("closeColorHover",o)]:fe,[h("closeColorPressed",o)]:me}}=c.value,R=Be(L);return{"--n-font-weight-strong":te,"--n-avatar-size-override":`calc(${A} - 8px)`,"--n-bezier":w,"--n-border-radius":V,"--n-border":ve,"--n-close-icon-size":he,"--n-close-color-pressed":me,"--n-close-color-hover":fe,"--n-close-border-radius":se,"--n-close-icon-color":G,"--n-close-icon-color-hover":be,"--n-close-icon-color-pressed":pe,"--n-close-icon-color-disabled":G,"--n-close-margin-top":R.top,"--n-close-margin-right":R.right,"--n-close-margin-bottom":R.bottom,"--n-close-margin-left":R.left,"--n-close-size":de,"--n-color":s||(C.value?ie:ge),"--n-color-checkable":O,"--n-color-checked":ne,"--n-color-checked-hover":ae,"--n-color-checked-pressed":ce,"--n-color-hover-checkable":U,"--n-color-pressed-checkable":le,"--n-font-size":Ce,"--n-height":A,"--n-opacity-disabled":D,"--n-padding":T,"--n-text-color":x||ue,"--n-text-color-checkable":W,"--n-text-color-checked":N,"--n-text-color-hover-checkable":F,"--n-text-color-pressed-checkable":j}}),_=n?re("tag",z(()=>{let o="";const{type:s,color:{color:x,textColor:b}={}}=e;return o+=s[0],o+=a.value[0],x&&(o+=`a${Q(x)}`),b&&(o+=`b${Q(b)}`),C.value&&(o+="c"),o}),S,e):void 0;return{...P,rtlEnabled:$,mergedClsPrefix:p,contentRef:l,mergedBordered:C,handleClick:v,handleCloseClick:k,cssVars:n?void 0:S,themeClass:_?.themeClass,onRender:_?.onRender}},render(){const{mergedClsPrefix:e,rtlEnabled:l,closable:C,color:{borderColor:p}={},round:n,onRender:d,$slots:t}=this;d?.();const a=J(t.avatar,v=>v&&(i(),g("div",{class:m(`${e}-tag__avatar`)},[u(()=>v)],2))),c=J(t.icon,v=>v&&(i(),g("div",{class:m(`${e}-tag__icon`)},[u(()=>v)],2)));return i(),g("div",{class:m([`${e}-tag`,this.themeClass,{[`${e}-tag--rtl`]:l,[`${e}-tag--strong`]:this.strong,[`${e}-tag--disabled`]:this.disabled,[`${e}-tag--checkable`]:this.checkable,[`${e}-tag--checked`]:this.checkable&&this.checked,[`${e}-tag--round`]:n,[`${e}-tag--avatar`]:a,[`${e}-tag--icon`]:c,[`${e}-tag--closable`]:C}]),style:q(this.cssVars),onClick:this.handleClick,onMouseenter:this.onMouseenter,onMouseleave:this.onMouseleave},[u(()=>c||a),I("span",{class:m(`${e}-tag__content`),ref:"contentRef"},[u(()=>this.$slots.default?.())],2),!this.checkable&&C?(i(),K(Pe,{key:0,clsPrefix:e,class:m(`${e}-tag__close`),disabled:this.disabled,onClick:this.handleCloseClick,focusable:this.internalCloseFocusable,round:n,isButtonTag:this.internalCloseIsButtonTag,absolute:!0},null,8,["clsPrefix","class","disabled","onClick","focusable","round","isButtonTag"])):u(()=>null),!this.checkable&&this.mergedBordered?(i(),g("div",{key:2,class:m(`${e}-tag__border`),style:q({borderColor:p})},null,6)):u(()=>null)],46,Ne)}});const Ze={class:"surface section-card"},Ke={class:"section-heading"},qe={key:0,class:"muted"},Ae={class:"section-body"},Ye=E({__name:"SectionCard",props:{title:{},description:{}},setup(e){return(l,C)=>(i(),g("section",Ze,[I("header",Ke,[I("div",null,[I("h2",null,X(e.title),1),e.description?(i(),g("p",qe,X(e.description),1)):Me("",!0)]),Y(l.$slots,"actions")]),I("div",Ae,[Y(l.$slots,"default")])]))}});export{Qe as E,Xe as T,Ye as _};
