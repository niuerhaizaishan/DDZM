import{d as X,b7 as j,bk as V,o as s,f as g,j as $,aQ as ee,Q as $e,_ as m,D as R,$ as S,az as te,au as W,aa as Y,bo as ke,r as F,ai as re,bp as q,ab as oe,aq as xe,aG as Be,G as Ee,O as Re,bq as Fe,x as z,br as Te,as as A,b4 as Me,b1 as He,b3 as Oe,a6 as n,bs as _,a7 as h,a8 as y,ag as B,aT as De,a9 as ne,bt as Pe,bu as Ie,bv as Ae,ad as We,bw as _e,am as E,bx as Ue,by as Le,al as K,g as G,F as Q,be as Ne,bf as je}from"./index-CS2evLq_.js";import{f as J}from"./create-DbCNpCOZ.js";import{u as Z}from"./Input-9G0LI2hk.js";const Xe=["onMouseenter","onMouseleave","onMousedown"],Ye={key:1,role:"none"};var qe=X({name:"NDrawerContent",inheritAttrs:!1,props:{blockScroll:Boolean,show:{type:Boolean,default:void 0},displayDirective:{type:String,required:!0},placement:{type:String,required:!0},contentClass:String,contentStyle:[Object,String],nativeScrollbar:{type:Boolean,required:!0},scrollbarProps:Object,trapFocus:{type:Boolean,default:!0},autoFocus:{type:Boolean,default:!0},showMask:{type:[Boolean,String],required:!0},maxWidth:Number,maxHeight:Number,minWidth:Number,minHeight:Number,resizable:Boolean,onClickoutside:Function,onAfterLeave:Function,onAfterEnter:Function,onEsc:Function},setup(e){const t=F(!!e.show),r=F(null),v=re(q);let f=0,C="",u=null;const p=F(!1),w=F(!1),k=z(()=>e.placement==="top"||e.placement==="bottom"),{mergedClsPrefixRef:T,mergedRtlRef:M}=oe(e),H=xe("Drawer",M,T),x=o,b=i=>{w.value=!0,f=k.value?i.clientY:i.clientX,C=document.body.style.cursor,document.body.style.cursor=k.value?"ns-resize":"ew-resize",document.body.addEventListener("mousemove",D),document.body.addEventListener("mouseleave",x),document.body.addEventListener("mouseup",o)},P=()=>{u!==null&&(window.clearTimeout(u),u=null),w.value?p.value=!0:u=window.setTimeout(()=>{p.value=!0},300)},U=()=>{u!==null&&(window.clearTimeout(u),u=null),p.value=!1},{doUpdateHeight:L,doUpdateWidth:N}=v,O=i=>{const{maxWidth:a}=e;if(a&&i>a)return a;const{minWidth:d}=e;return d&&i<d?d:i},I=i=>{const{maxHeight:a}=e;if(a&&i>a)return a;const{minHeight:d}=e;return d&&i<d?d:i};function D(i){if(w.value)if(k.value){let a=r.value?.offsetHeight||0;const d=f-i.clientY;a+=e.placement==="bottom"?d:-d,a=I(a),L(a),f=i.clientY}else{let a=r.value?.offsetWidth||0;const d=f-i.clientX;a+=e.placement==="right"?d:-d,a=O(a),N(a),f=i.clientX}}function o(){w.value&&(f=0,w.value=!1,document.body.style.cursor=C,document.body.removeEventListener("mousemove",D),document.body.removeEventListener("mouseup",o),document.body.removeEventListener("mouseleave",x))}Be(()=>{e.show&&(t.value=!0)}),Ee(()=>e.show,i=>{i||o()}),Re(()=>{o()});const l=z(()=>{const{show:i}=e,a=[[V,i]];return e.showMask||a.push([Te,e.onClickoutside,void 0,{capture:!0}]),a});function c(){t.value=!1,e.onAfterLeave?.()}return Fe(z(()=>e.blockScroll&&t.value)),A(Me,r),A(He,null),A(Oe,null),{bodyRef:r,rtlEnabled:H,mergedClsPrefix:v.mergedClsPrefixRef,isMounted:v.isMountedRef,mergedTheme:v.mergedThemeRef,displayed:t,transitionName:z(()=>({right:"slide-in-from-right-transition",left:"slide-in-from-left-transition",top:"slide-in-from-top-transition",bottom:"slide-in-from-bottom-transition"})[e.placement]),handleAfterLeave:c,bodyDirectives:l,handleMousedownResizeTrigger:b,handleMouseenterResizeTrigger:P,handleMouseleaveResizeTrigger:U,isDragging:w,isHoverOnResizeTrigger:p}},render(){const{$slots:e,mergedClsPrefix:t}=this;return this.displayDirective==="show"||this.displayed||this.show?j((s(),g("div",Ye,[(s(),$(ke,{disabled:!this.showMask||!this.trapFocus,active:this.show,autoFocus:this.autoFocus,onEsc:this.onEsc},{default:()=>(s(),$(ee,{name:this.transitionName,appear:this.isMounted,onAfterEnter:this.onAfterEnter,onAfterLeave:this.handleAfterLeave},{default:()=>j($e("div",W(this.$attrs,{role:"dialog",ref:"bodyRef","aria-modal":"true",class:[`${t}-drawer`,this.rtlEnabled&&`${t}-drawer--rtl`,`${t}-drawer--${this.placement}-placement`,this.isDragging&&`${t}-drawer--unselectable`,this.nativeScrollbar&&`${t}-drawer--native-scrollbar`]}),[this.resizable?(s(),g("div",{key:2,class:m([`${t}-drawer__resize-trigger`,(this.isDragging||this.isHoverOnResizeTrigger)&&`${t}-drawer__resize-trigger--hover`]),onMouseenter:this.handleMouseenterResizeTrigger,onMouseleave:this.handleMouseleaveResizeTrigger,onMousedown:this.handleMousedownResizeTrigger},null,42,Xe)):null,this.nativeScrollbar?(s(),g("div",{key:3,class:m([`${t}-drawer-content-wrapper`,this.contentClass]),style:R(this.contentStyle),role:"none"},[S(()=>e.default?.())],6)):(s(),$(te,W({key:4},this.scrollbarProps,{contentStyle:this.contentStyle,contentClass:[`${t}-drawer-content-wrapper`,this.contentClass],theme:this.mergedTheme.peers.Scrollbar,themeOverrides:this.mergedTheme.peerOverrides.Scrollbar}),Y(e),1040,["contentStyle","contentClass","theme","themeOverrides"]))]),this.bodyDirectives)},1032,["name","appear","onAfterEnter","onAfterLeave"]))},1032,["disabled","active","autoFocus","onEsc"]))])),[[V,this.displayDirective==="if"||this.displayed||this.show]]):null}});const{cubicBezierEaseIn:Ve,cubicBezierEaseOut:Ke}=_;function Ge({duration:e="0.3s",leaveDuration:t="0.2s",name:r="slide-in-from-bottom"}={}){return[n(`&.${r}-transition-leave-active`,{transition:`transform ${t} ${Ve}`}),n(`&.${r}-transition-enter-active`,{transition:`transform ${e} ${Ke}`}),n(`&.${r}-transition-enter-to`,{transform:"translateY(0)"}),n(`&.${r}-transition-enter-from`,{transform:"translateY(100%)"}),n(`&.${r}-transition-leave-from`,{transform:"translateY(0)"}),n(`&.${r}-transition-leave-to`,{transform:"translateY(100%)"})]}const{cubicBezierEaseIn:Qe,cubicBezierEaseOut:Je}=_;function Ze({duration:e="0.3s",leaveDuration:t="0.2s",name:r="slide-in-from-left"}={}){return[n(`&.${r}-transition-leave-active`,{transition:`transform ${t} ${Qe}`}),n(`&.${r}-transition-enter-active`,{transition:`transform ${e} ${Je}`}),n(`&.${r}-transition-enter-to`,{transform:"translateX(0)"}),n(`&.${r}-transition-enter-from`,{transform:"translateX(-100%)"}),n(`&.${r}-transition-leave-from`,{transform:"translateX(0)"}),n(`&.${r}-transition-leave-to`,{transform:"translateX(-100%)"})]}const{cubicBezierEaseIn:et,cubicBezierEaseOut:tt}=_;function rt({duration:e="0.3s",leaveDuration:t="0.2s",name:r="slide-in-from-right"}={}){return[n(`&.${r}-transition-leave-active`,{transition:`transform ${t} ${et}`}),n(`&.${r}-transition-enter-active`,{transition:`transform ${e} ${tt}`}),n(`&.${r}-transition-enter-to`,{transform:"translateX(0)"}),n(`&.${r}-transition-enter-from`,{transform:"translateX(100%)"}),n(`&.${r}-transition-leave-from`,{transform:"translateX(0)"}),n(`&.${r}-transition-leave-to`,{transform:"translateX(100%)"})]}const{cubicBezierEaseIn:ot,cubicBezierEaseOut:nt}=_;function it({duration:e="0.3s",leaveDuration:t="0.2s",name:r="slide-in-from-top"}={}){return[n(`&.${r}-transition-leave-active`,{transition:`transform ${t} ${ot}`}),n(`&.${r}-transition-enter-active`,{transition:`transform ${e} ${nt}`}),n(`&.${r}-transition-enter-to`,{transform:"translateY(0)"}),n(`&.${r}-transition-enter-from`,{transform:"translateY(-100%)"}),n(`&.${r}-transition-leave-from`,{transform:"translateY(0)"}),n(`&.${r}-transition-leave-to`,{transform:"translateY(-100%)"})]}var at=n([h("drawer",`
 word-break: break-word;
 line-height: var(--n-line-height);
 position: absolute;
 pointer-events: all;
 box-shadow: var(--n-box-shadow);
 transition:
 background-color .3s var(--n-bezier),
 color .3s var(--n-bezier);
 background-color: var(--n-color);
 color: var(--n-text-color);
 box-sizing: border-box;
 `,[rt(),Ze(),it(),Ge(),y("unselectable",`
 user-select: none; 
 -webkit-user-select: none;
 `),y("native-scrollbar",[h("drawer-content-wrapper",`
 overflow: auto;
 height: 100%;
 `)]),B("resize-trigger",`
 position: absolute;
 background-color: #0000;
 transition: background-color .3s var(--n-bezier);
 `,[y("hover",`
 background-color: var(--n-resize-trigger-color-hover);
 `)]),h("drawer-content-wrapper",`
 box-sizing: border-box;
 `),h("drawer-content",`
 height: 100%;
 display: flex;
 flex-direction: column;
 `,[y("native-scrollbar",[h("drawer-body-content-wrapper",`
 height: 100%;
 overflow: auto;
 `)]),h("drawer-body",`
 flex: 1 0 0;
 overflow: hidden;
 `),h("drawer-body-content-wrapper",`
 box-sizing: border-box;
 padding: var(--n-body-padding);
 `),h("drawer-header",`
 font-weight: var(--n-title-font-weight);
 line-height: 1;
 font-size: var(--n-title-font-size);
 color: var(--n-title-text-color);
 padding: var(--n-header-padding);
 transition: border .3s var(--n-bezier);
 border-bottom: 1px solid var(--n-divider-color);
 border-bottom: var(--n-header-border-bottom);
 display: flex;
 justify-content: space-between;
 align-items: center;
 `,[B("main",`
 flex: 1;
 `),B("close",`
 margin-left: 6px;
 transition:
 background-color .3s var(--n-bezier),
 color .3s var(--n-bezier);
 `)]),h("drawer-footer",`
 display: flex;
 justify-content: flex-end;
 border-top: var(--n-footer-border-top);
 transition: border .3s var(--n-bezier);
 padding: var(--n-footer-padding);
 `)]),y("right-placement",`
 top: 0;
 bottom: 0;
 right: 0;
 border-top-left-radius: var(--n-border-radius);
 border-bottom-left-radius: var(--n-border-radius);
 `,[B("resize-trigger",`
 width: 3px;
 height: 100%;
 top: 0;
 left: 0;
 transform: translateX(-1.5px);
 cursor: ew-resize;
 `)]),y("left-placement",`
 top: 0;
 bottom: 0;
 left: 0;
 border-top-right-radius: var(--n-border-radius);
 border-bottom-right-radius: var(--n-border-radius);
 `,[B("resize-trigger",`
 width: 3px;
 height: 100%;
 top: 0;
 right: 0;
 transform: translateX(1.5px);
 cursor: ew-resize;
 `)]),y("top-placement",`
 top: 0;
 left: 0;
 right: 0;
 border-bottom-left-radius: var(--n-border-radius);
 border-bottom-right-radius: var(--n-border-radius);
 `,[B("resize-trigger",`
 width: 100%;
 height: 3px;
 bottom: 0;
 left: 0;
 transform: translateY(1.5px);
 cursor: ns-resize;
 `)]),y("bottom-placement",`
 left: 0;
 bottom: 0;
 right: 0;
 border-top-left-radius: var(--n-border-radius);
 border-top-right-radius: var(--n-border-radius);
 `,[B("resize-trigger",`
 width: 100%;
 height: 3px;
 top: 0;
 left: 0;
 transform: translateY(-1.5px);
 cursor: ns-resize;
 `)])]),n("body",[n(">",[h("drawer-container",`
 position: fixed;
 `)])]),h("drawer-container",`
 position: relative;
 position: absolute;
 left: 0;
 right: 0;
 top: 0;
 bottom: 0;
 pointer-events: none;
 `,[n("> *",`
 pointer-events: all;
 `)]),h("drawer-mask",`
 background-color: rgba(0, 0, 0, .3);
 position: absolute;
 left: 0;
 right: 0;
 top: 0;
 bottom: 0;
 `,[y("invisible",`
 background-color: rgba(0, 0, 0, 0)
 `),De({enterDuration:"0.2s",leaveDuration:"0.2s",enterCubicBezier:"var(--n-bezier-in)",leaveCubicBezier:"var(--n-bezier-out)"})])]);const st=["onClick"],lt={...ne.props,show:Boolean,width:[Number,String],height:[Number,String],placement:{type:String,default:"right"},maskClosable:{type:Boolean,default:!0},showMask:{type:[Boolean,String],default:!0},to:[String,Object],displayDirective:{type:String,default:"if"},nativeScrollbar:{type:Boolean,default:!0},zIndex:Number,onMaskClick:Function,scrollbarProps:Object,contentClass:String,contentStyle:[Object,String],trapFocus:{type:Boolean,default:!0},onEsc:Function,autoFocus:{type:Boolean,default:!0},closeOnEsc:{type:Boolean,default:!0},blockScroll:{type:Boolean,default:!0},maxWidth:Number,maxHeight:Number,minWidth:Number,minHeight:Number,resizable:Boolean,defaultWidth:{type:[Number,String],default:251},defaultHeight:{type:[Number,String],default:251},onUpdateWidth:[Function,Array],onUpdateHeight:[Function,Array],"onUpdate:width":[Function,Array],"onUpdate:height":[Function,Array],"onUpdate:show":[Function,Array],onUpdateShow:[Function,Array],onAfterEnter:Function,onAfterLeave:Function,drawerStyle:[String,Object],drawerClass:String,target:null,onShow:Function,onHide:Function};var ft=X({name:"Drawer",inheritAttrs:!1,props:lt,setup(e){const{mergedClsPrefixRef:t,namespaceRef:r,inlineThemeDisabled:v}=oe(e),f=Ie(),C=ne("Drawer","-drawer",at,Le,e,t),u=F(e.defaultWidth),p=F(e.defaultHeight),w=Z(K(e,"width"),u),k=Z(K(e,"height"),p),T=z(()=>{const{placement:o}=e;return o==="top"||o==="bottom"?"":J(w.value)}),M=z(()=>{const{placement:o}=e;return o==="left"||o==="right"?"":J(k.value)}),H=o=>{const{onUpdateWidth:l,"onUpdate:width":c}=e;l&&E(l,o),c&&E(c,o),u.value=o},x=o=>{const{onUpdateHeight:l,"onUpdate:width":c}=e;l&&E(l,o),c&&E(c,o),p.value=o},b=z(()=>[{width:T.value,height:M.value},e.drawerStyle||""]);function P(o){const{onMaskClick:l,maskClosable:c}=e;c&&O(!1),l&&l(o)}function U(o){P(o)}const L=Ae();function N(o){e.onEsc?.(),e.show&&e.closeOnEsc&&_e(o)&&(L.value||O(!1))}function O(o){const{onHide:l,onUpdateShow:c,"onUpdate:show":i}=e;c&&E(c,o),i&&E(i,o),l&&!o&&E(l,o)}A(q,{isMountedRef:f,mergedThemeRef:C,mergedClsPrefixRef:t,doUpdateShow:O,doUpdateHeight:x,doUpdateWidth:H});const I=z(()=>{const{common:{cubicBezierEaseInOut:o,cubicBezierEaseIn:l,cubicBezierEaseOut:c},self:{color:i,textColor:a,boxShadow:d,lineHeight:ie,headerPadding:ae,footerPadding:se,borderRadius:le,bodyPadding:de,titleFontSize:ce,titleTextColor:ue,titleFontWeight:he,headerBorderBottom:fe,footerBorderTop:be,closeIconColor:me,closeIconColorHover:ge,closeIconColorPressed:ve,closeColorHover:pe,closeColorPressed:we,closeIconSize:ye,closeSize:Se,closeBorderRadius:Ce,resizableTriggerColorHover:ze}}=C.value;return{"--n-line-height":ie,"--n-color":i,"--n-border-radius":le,"--n-text-color":a,"--n-box-shadow":d,"--n-bezier":o,"--n-bezier-out":c,"--n-bezier-in":l,"--n-header-padding":ae,"--n-body-padding":de,"--n-footer-padding":se,"--n-title-text-color":ue,"--n-title-font-size":ce,"--n-title-font-weight":he,"--n-header-border-bottom":fe,"--n-footer-border-top":be,"--n-close-icon-color":me,"--n-close-icon-color-hover":ge,"--n-close-icon-color-pressed":ve,"--n-close-size":Se,"--n-close-color-hover":pe,"--n-close-color-pressed":we,"--n-close-icon-size":ye,"--n-close-border-radius":Ce,"--n-resize-trigger-color-hover":ze}}),D=v?We("drawer",void 0,I,e):void 0;return{mergedClsPrefix:t,namespace:r,mergedBodyStyle:b,handleOutsideClick:U,handleMaskClick:P,handleEsc:N,mergedTheme:C,cssVars:v?void 0:I,themeClass:D?.themeClass,onRender:D?.onRender,isMounted:f}},render(){const{mergedClsPrefix:e}=this;return s(),$(Pe,{to:this.to,show:this.show},{default:()=>(this.onRender?.(),j((s(),g("div",{class:m([`${e}-drawer-container`,this.namespace,this.themeClass]),style:R(this.cssVars),role:"none"},[this.showMask?(s(),$(ee,{key:0,name:"fade-in-transition",appear:this.isMounted},{default:()=>this.show?(s(),g("div",{key:1,"aria-hidden":!0,class:m([`${e}-drawer-mask`,this.showMask==="transparent"&&`${e}-drawer-mask--invisible`]),onClick:this.handleMaskClick},null,10,st)):null},1032,["appear"])):S(()=>null),(s(),$(qe,W(this.$attrs,{class:[this.drawerClass,this.$attrs.class],style:[this.mergedBodyStyle,this.$attrs.style],blockScroll:this.blockScroll,contentStyle:this.contentStyle,contentClass:this.contentClass,placement:this.placement,scrollbarProps:this.scrollbarProps,show:this.show,displayDirective:this.displayDirective,nativeScrollbar:this.nativeScrollbar,onAfterEnter:this.onAfterEnter,onAfterLeave:this.onAfterLeave,trapFocus:this.trapFocus,autoFocus:this.autoFocus,resizable:this.resizable,maxHeight:this.maxHeight,minHeight:this.minHeight,maxWidth:this.maxWidth,minWidth:this.minWidth,showMask:this.showMask,onEsc:this.handleEsc,onClickoutside:this.handleOutsideClick}),Y(this.$slots),1040,["class","style","blockScroll","contentStyle","contentClass","placement","scrollbarProps","show","displayDirective","nativeScrollbar","onAfterEnter","onAfterLeave","trapFocus","autoFocus","resizable","maxHeight","minHeight","maxWidth","minWidth","showMask","onEsc","onClickoutside"]))],6)),[[Ue,{zIndex:this.zIndex,enabled:this.show}]]))},1032,["to","show"])}});const dt={title:String,headerClass:String,headerStyle:[Object,String],footerClass:String,footerStyle:[Object,String],bodyClass:String,bodyStyle:[Object,String],bodyContentClass:String,bodyContentStyle:[Object,String],nativeScrollbar:{type:Boolean,default:!0},scrollbarProps:Object,closable:Boolean};var bt=X({name:"DrawerContent",props:dt,slots:Object,setup(){const e=re(q,null);e||Ne("drawer-content","`n-drawer-content` must be placed inside `n-drawer`.");const{doUpdateShow:t}=e;function r(){t(!1)}return{handleCloseClick:r,mergedTheme:e.mergedThemeRef,mergedClsPrefix:e.mergedClsPrefixRef}},render(){const{title:e,mergedClsPrefix:t,nativeScrollbar:r,mergedTheme:v,bodyClass:f,bodyStyle:C,bodyContentClass:u,bodyContentStyle:p,headerClass:w,headerStyle:k,footerClass:T,footerStyle:M,scrollbarProps:H,closable:x,$slots:b}=this;return s(),g("div",{role:"none",class:m([`${t}-drawer-content`,r&&`${t}-drawer-content--native-scrollbar`])},[b.header||e||x?(s(),g("div",{key:0,class:m([`${t}-drawer-header`,w]),style:R(k),role:"none"},[G("div",{class:m(`${t}-drawer-header__main`),role:"heading","aria-level":"1"},[b.header!==void 0?(s(),g(Q,{key:0},[S(()=>b.header())],64)):(s(),g(Q,{key:1},[S(()=>e)],64))],2),S(()=>x&&(s(),$(je,{onClick:this.handleCloseClick,clsPrefix:t,class:m(`${t}-drawer-header__close`),absolute:!0},null,8,["onClick","clsPrefix","class"])))],6)):S(()=>null),r?(s(),g("div",{key:2,class:m([`${t}-drawer-body`,f]),style:R(C),role:"none"},[G("div",{class:m([`${t}-drawer-body-content-wrapper`,u]),style:R(p),role:"none"},[S(()=>b.default?.())],6)],6)):(s(),$(te,W({key:3,themeOverrides:v.peerOverrides.Scrollbar,theme:v.peers.Scrollbar},H,{class:`${t}-drawer-body`,contentClass:[`${t}-drawer-body-content-wrapper`,u],contentStyle:p}),Y(b),1040,["themeOverrides","theme","class","contentClass","contentStyle"])),b.footer?(s(),g("div",{key:4,class:m([`${t}-drawer-footer`,T]),style:R(M),role:"none"},[S(()=>b.footer())],6)):S(()=>null)],2)}});export{bt as D,ft as a};
