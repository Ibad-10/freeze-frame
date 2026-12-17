import{B as e,C as t,D as n,F as r,H as i,I as a,L as o,M as s,O as c,P as l,R as u,S as d,T as ee,_ as te,a as f,b as p,c as m,d as h,f as ne,g as re,i as ie,j as ae,k as g,m as oe,o as se,p as _,r as ce,s as v,t as le,u as ue,w as y,x as b,y as x,z as S}from"./three.module-Xst-N-qQ.js";var de={name:`CopyShader`,uniforms:{tDiffuse:{value:null},opacity:{value:1}},vertexShader:`

		varying vec2 vUv;

		void main() {

			vUv = uv;
			gl_Position = projectionMatrix * modelViewMatrix * vec4( position, 1.0 );

		}`,fragmentShader:`

		uniform float opacity;

		uniform sampler2D tDiffuse;

		varying vec2 vUv;

		void main() {

			vec4 texel = texture2D( tDiffuse, vUv );
			gl_FragColor = opacity * texel;


		}`},C=class{constructor(){this.isPass=!0,this.enabled=!0,this.needsSwap=!0,this.clear=!1,this.renderToScreen=!1}setSize(){}render(){console.error(`THREE.Pass: .render() must be implemented in derived pass.`)}dispose(){}},w=new y(-1,1,1,-1,0,1),T=new class extends ie{constructor(){super(),this.setAttribute(`position`,new h([-1,3,0,-1,-1,0,3,-1,0],3)),this.setAttribute(`uv`,new h([0,2,0,0,2,0],2))}},E=class{constructor(e){this._mesh=new x(T,e)}dispose(){this._mesh.geometry.dispose()}render(e){e.render(this._mesh,w)}get material(){return this._mesh.material}set material(e){this._mesh.material=e}},D=class extends C{constructor(e,t=`tDiffuse`){super(),this.textureID=t,this.uniforms=null,this.material=null,e instanceof r?(this.uniforms=e.uniforms,this.material=e):e&&(this.uniforms=u.clone(e.uniforms),this.material=new r({name:e.name===void 0?`unspecified`:e.name,defines:Object.assign({},e.defines),uniforms:this.uniforms,vertexShader:e.vertexShader,fragmentShader:e.fragmentShader})),this._fsQuad=new E(this.material)}render(e,t,n){this.uniforms[this.textureID]&&(this.uniforms[this.textureID].value=n.texture),this._fsQuad.material=this.material,this.renderToScreen?(e.setRenderTarget(null),this._fsQuad.render(e)):(e.setRenderTarget(t),this.clear&&e.clear(e.autoClearColor,e.autoClearDepth,e.autoClearStencil),this._fsQuad.render(e))}dispose(){this.material.dispose(),this._fsQuad.dispose()}},O=class extends C{constructor(e,t){super(),this.scene=e,this.camera=t,this.clear=!0,this.needsSwap=!1,this.inverse=!1}render(e,t,n){let r=e.getContext(),i=e.state,a,o;i.buffers.color.setMask(!1),i.buffers.depth.setMask(!1),i.buffers.color.setLocked(!0),i.buffers.depth.setLocked(!0),this.inverse?(a=0,o=1):(a=1,o=0),i.buffers.stencil.setTest(!0),i.buffers.stencil.setOp(r.REPLACE,r.REPLACE,r.REPLACE),i.buffers.stencil.setFunc(r.ALWAYS,a,0xffffffff),i.buffers.stencil.setClear(o),i.buffers.stencil.setLocked(!0),e.setRenderTarget(n),this.clear&&e.clear(),e.render(this.scene,this.camera),e.setRenderTarget(t),this.clear&&e.clear(),e.render(this.scene,this.camera),i.buffers.color.setLocked(!1),i.buffers.depth.setLocked(!1),i.buffers.color.setMask(!0),i.buffers.depth.setMask(!0),i.buffers.stencil.setLocked(!1),i.buffers.stencil.setFunc(r.EQUAL,1,0xffffffff),i.buffers.stencil.setOp(r.KEEP,r.KEEP,r.KEEP),i.buffers.stencil.setLocked(!0)}},et=class extends C{constructor(){super(),this.needsSwap=!1}render(e){e.state.buffers.stencil.setLocked(!1),e.state.buffers.stencil.setTest(!1)}},tt=class{constructor(e,t){if(this.renderer=e,this._pixelRatio=e.getPixelRatio(),t===void 0){let n=e.getSize(new S);this._width=n.width,this._height=n.height,t=new i(this._width*this._pixelRatio,this._height*this._pixelRatio,{type:_}),t.texture.name=`EffectComposer.rt1`}else this._width=t.width,this._height=t.height;this.renderTarget1=t,this.renderTarget2=t.clone(),this.renderTarget2.texture.name=`EffectComposer.rt2`,this.writeBuffer=this.renderTarget1,this.readBuffer=this.renderTarget2,this.renderToScreen=!0,this.passes=[],this.copyPass=new D(de),this.copyPass.material.blending=0,this.timer=new o}swapBuffers(){let e=this.readBuffer;this.readBuffer=this.writeBuffer,this.writeBuffer=e}addPass(e){this.passes.push(e),e.setSize(this._width*this._pixelRatio,this._height*this._pixelRatio)}insertPass(e,t){this.passes.splice(t,0,e),e.setSize(this._width*this._pixelRatio,this._height*this._pixelRatio)}removePass(e){let t=this.passes.indexOf(e);t!==-1&&this.passes.splice(t,1)}isLastEnabledPass(e){for(let t=e+1;t<this.passes.length;t++)if(this.passes[t].enabled)return!1;return!0}render(e){this.timer.update(),e===void 0&&(e=this.timer.getDelta());let t=this.renderer.getRenderTarget(),n=!1;for(let t=0,r=this.passes.length;t<r;t++){let r=this.passes[t];if(r.enabled!==!1){if(r.renderToScreen=this.renderToScreen&&this.isLastEnabledPass(t),r.render(this.renderer,this.writeBuffer,this.readBuffer,e,n),r.needsSwap){if(n){let t=this.renderer.getContext(),n=this.renderer.state.buffers.stencil;n.setFunc(t.NOTEQUAL,1,0xffffffff),this.copyPass.render(this.renderer,this.writeBuffer,this.readBuffer,e),n.setFunc(t.EQUAL,1,0xffffffff)}this.swapBuffers()}O!==void 0&&(r instanceof O?n=!0:r instanceof et&&(n=!1))}}this.renderer.setRenderTarget(t)}reset(e){if(e===void 0){let t=this.renderer.getSize(new S);this._pixelRatio=this.renderer.getPixelRatio(),this._width=t.width,this._height=t.height,(e=this.renderTarget1.clone()).setSize(this._width*this._pixelRatio,this._height*this._pixelRatio)}this.renderTarget1.dispose(),this.renderTarget2.dispose(),this.renderTarget1=e,this.renderTarget2=e.clone(),this.writeBuffer=this.renderTarget1,this.readBuffer=this.renderTarget2}setSize(e,t){this._width=e,this._height=t;let n=this._width*this._pixelRatio,r=this._height*this._pixelRatio;this.renderTarget1.setSize(n,r),this.renderTarget2.setSize(n,r);for(let e=0;e<this.passes.length;e++)this.passes[e].setSize(n,r)}setPixelRatio(e){this._pixelRatio=e,this.setSize(this._width,this._height)}dispose(){this.renderTarget1.dispose(),this.renderTarget2.dispose(),this.copyPass.dispose()}},nt=class extends C{constructor(e,t,n=null,r=null,i=null){super(),this.scene=e,this.camera=t,this.overrideMaterial=n,this.clearColor=r,this.clearAlpha=i,this.clear=!0,this.clearDepth=!1,this.needsSwap=!1,this.isRenderPass=!0,this._oldClearColor=new v}render(e,t,n){let r=e.autoClear,i,a;e.autoClear=!1,this.overrideMaterial!==null&&(a=this.scene.overrideMaterial,this.scene.overrideMaterial=this.overrideMaterial),this.clearColor!==null&&(e.getClearColor(this._oldClearColor),e.setClearColor(this.clearColor,e.getClearAlpha())),this.clearAlpha!==null&&(i=e.getClearAlpha(),e.setClearAlpha(this.clearAlpha)),this.clearDepth==1&&e.clearDepth(),e.setRenderTarget(this.renderToScreen?null:n),this.clear===!0&&e.clear(e.autoClearColor,e.autoClearDepth,e.autoClearStencil),e.render(this.scene,this.camera),this.clearColor!==null&&e.setClearColor(this._oldClearColor),this.clearAlpha!==null&&e.setClearAlpha(i),this.overrideMaterial!==null&&(this.scene.overrideMaterial=a),e.autoClear=r}},k={name:`BokehShader`,defines:{DEPTH_PACKING:1,PERSPECTIVE_CAMERA:1},uniforms:{tColor:{value:null},tDepth:{value:null},focus:{value:1},aspect:{value:1},aperture:{value:.025},maxblur:{value:.01},nearClip:{value:1},farClip:{value:1e3}},vertexShader:`

		varying vec2 vUv;

		void main() {

			vUv = uv;
			gl_Position = projectionMatrix * modelViewMatrix * vec4( position, 1.0 );

		}`,fragmentShader:`

		#include <common>

		varying vec2 vUv;

		uniform sampler2D tColor;
		uniform sampler2D tDepth;

		uniform float maxblur; // max blur amount
		uniform float aperture; // aperture - bigger values for shallower depth of field

		uniform float nearClip;
		uniform float farClip;

		uniform float focus;
		uniform float aspect;

		#include <packing>

		float getDepth( const in vec2 screenPosition ) {
			#if DEPTH_PACKING == 1
			return unpackRGBAToDepth( texture2D( tDepth, screenPosition ) );
			#else
			return texture2D( tDepth, screenPosition ).x;
			#endif
		}

		float getViewZ( const in float depth ) {
			#if PERSPECTIVE_CAMERA == 1
			return perspectiveDepthToViewZ( depth, nearClip, farClip );
			#else
			return orthographicDepthToViewZ( depth, nearClip, farClip );
			#endif
		}


		void main() {

			vec2 aspectcorrect = vec2( 1.0, aspect );

			float viewZ = getViewZ( getDepth( vUv ) );

			float factor = ( focus + viewZ ); // viewZ is <= 0, so this is a difference equation

			vec2 dofblur = vec2 ( clamp( factor * aperture, -maxblur, maxblur ) );

			vec2 dofblur9 = dofblur * 0.9;
			vec2 dofblur7 = dofblur * 0.7;
			vec2 dofblur4 = dofblur * 0.4;

			vec4 col = vec4( 0.0 );

			col += texture2D( tColor, vUv.xy );
			col += texture2D( tColor, vUv.xy + ( vec2(  0.0,   0.4  ) * aspectcorrect ) * dofblur );
			col += texture2D( tColor, vUv.xy + ( vec2(  0.15,  0.37 ) * aspectcorrect ) * dofblur );
			col += texture2D( tColor, vUv.xy + ( vec2(  0.29,  0.29 ) * aspectcorrect ) * dofblur );
			col += texture2D( tColor, vUv.xy + ( vec2( -0.37,  0.15 ) * aspectcorrect ) * dofblur );
			col += texture2D( tColor, vUv.xy + ( vec2(  0.40,  0.0  ) * aspectcorrect ) * dofblur );
			col += texture2D( tColor, vUv.xy + ( vec2(  0.37, -0.15 ) * aspectcorrect ) * dofblur );
			col += texture2D( tColor, vUv.xy + ( vec2(  0.29, -0.29 ) * aspectcorrect ) * dofblur );
			col += texture2D( tColor, vUv.xy + ( vec2( -0.15, -0.37 ) * aspectcorrect ) * dofblur );
			col += texture2D( tColor, vUv.xy + ( vec2(  0.0,  -0.4  ) * aspectcorrect ) * dofblur );
			col += texture2D( tColor, vUv.xy + ( vec2( -0.15,  0.37 ) * aspectcorrect ) * dofblur );
			col += texture2D( tColor, vUv.xy + ( vec2( -0.29,  0.29 ) * aspectcorrect ) * dofblur );
			col += texture2D( tColor, vUv.xy + ( vec2(  0.37,  0.15 ) * aspectcorrect ) * dofblur );
			col += texture2D( tColor, vUv.xy + ( vec2( -0.4,   0.0  ) * aspectcorrect ) * dofblur );
			col += texture2D( tColor, vUv.xy + ( vec2( -0.37, -0.15 ) * aspectcorrect ) * dofblur );
			col += texture2D( tColor, vUv.xy + ( vec2( -0.29, -0.29 ) * aspectcorrect ) * dofblur );
			col += texture2D( tColor, vUv.xy + ( vec2(  0.15, -0.37 ) * aspectcorrect ) * dofblur );

			col += texture2D( tColor, vUv.xy + ( vec2(  0.15,  0.37 ) * aspectcorrect ) * dofblur9 );
			col += texture2D( tColor, vUv.xy + ( vec2( -0.37,  0.15 ) * aspectcorrect ) * dofblur9 );
			col += texture2D( tColor, vUv.xy + ( vec2(  0.37, -0.15 ) * aspectcorrect ) * dofblur9 );
			col += texture2D( tColor, vUv.xy + ( vec2( -0.15, -0.37 ) * aspectcorrect ) * dofblur9 );
			col += texture2D( tColor, vUv.xy + ( vec2( -0.15,  0.37 ) * aspectcorrect ) * dofblur9 );
			col += texture2D( tColor, vUv.xy + ( vec2(  0.37,  0.15 ) * aspectcorrect ) * dofblur9 );
			col += texture2D( tColor, vUv.xy + ( vec2( -0.37, -0.15 ) * aspectcorrect ) * dofblur9 );
			col += texture2D( tColor, vUv.xy + ( vec2(  0.15, -0.37 ) * aspectcorrect ) * dofblur9 );

			col += texture2D( tColor, vUv.xy + ( vec2(  0.29,  0.29 ) * aspectcorrect ) * dofblur7 );
			col += texture2D( tColor, vUv.xy + ( vec2(  0.40,  0.0  ) * aspectcorrect ) * dofblur7 );
			col += texture2D( tColor, vUv.xy + ( vec2(  0.29, -0.29 ) * aspectcorrect ) * dofblur7 );
			col += texture2D( tColor, vUv.xy + ( vec2(  0.0,  -0.4  ) * aspectcorrect ) * dofblur7 );
			col += texture2D( tColor, vUv.xy + ( vec2( -0.29,  0.29 ) * aspectcorrect ) * dofblur7 );
			col += texture2D( tColor, vUv.xy + ( vec2( -0.4,   0.0  ) * aspectcorrect ) * dofblur7 );
			col += texture2D( tColor, vUv.xy + ( vec2( -0.29, -0.29 ) * aspectcorrect ) * dofblur7 );
			col += texture2D( tColor, vUv.xy + ( vec2(  0.0,   0.4  ) * aspectcorrect ) * dofblur7 );

			col += texture2D( tColor, vUv.xy + ( vec2(  0.29,  0.29 ) * aspectcorrect ) * dofblur4 );
			col += texture2D( tColor, vUv.xy + ( vec2(  0.4,   0.0  ) * aspectcorrect ) * dofblur4 );
			col += texture2D( tColor, vUv.xy + ( vec2(  0.29, -0.29 ) * aspectcorrect ) * dofblur4 );
			col += texture2D( tColor, vUv.xy + ( vec2(  0.0,  -0.4  ) * aspectcorrect ) * dofblur4 );
			col += texture2D( tColor, vUv.xy + ( vec2( -0.29,  0.29 ) * aspectcorrect ) * dofblur4 );
			col += texture2D( tColor, vUv.xy + ( vec2( -0.4,   0.0  ) * aspectcorrect ) * dofblur4 );
			col += texture2D( tColor, vUv.xy + ( vec2( -0.29, -0.29 ) * aspectcorrect ) * dofblur4 );
			col += texture2D( tColor, vUv.xy + ( vec2(  0.0,   0.4  ) * aspectcorrect ) * dofblur4 );

			gl_FragColor = col / 41.0;
			gl_FragColor.a = 1.0;

		}`},rt=class extends C{constructor(e,n,a){super(),this.scene=e,this.camera=n;let o=a.focus===void 0?1:a.focus,s=a.aperture===void 0?.025:a.aperture,l=a.maxblur===void 0?1:a.maxblur;this._renderTargetDepth=new i(1,1,{minFilter:t,magFilter:t,type:_}),this._renderTargetDepth.texture.name=`BokehPass.depth`,this._materialDepth=new b,this._materialDepth.depthPacking=c,this._materialDepth.blending=0;let d=u.clone(k.uniforms);d.tDepth.value=this._renderTargetDepth.texture,d.focus.value=o,d.aspect.value=n.aspect,d.aperture.value=s,d.maxblur.value=l,d.nearClip.value=n.near,d.farClip.value=n.far,this.materialBokeh=new r({defines:Object.assign({},k.defines),uniforms:d,vertexShader:k.vertexShader,fragmentShader:k.fragmentShader}),this.uniforms=d,this._fsQuad=new E(this.materialBokeh),this._oldClearColor=new v}render(e,t,n){this.scene.overrideMaterial=this._materialDepth,e.getClearColor(this._oldClearColor);let r=e.getClearAlpha(),i=e.autoClear;e.autoClear=!1,e.setClearColor(0xffffff),e.setClearAlpha(1),e.setRenderTarget(this._renderTargetDepth),e.clear(),e.render(this.scene,this.camera),this.uniforms.tColor.value=n.texture,this.uniforms.nearClip.value=this.camera.near,this.uniforms.farClip.value=this.camera.far,this.renderToScreen?(e.setRenderTarget(null),this._fsQuad.render(e)):(e.setRenderTarget(t),e.clear(),this._fsQuad.render(e)),this.scene.overrideMaterial=null,e.setClearColor(this._oldClearColor),e.setClearAlpha(r),e.autoClear=i}setSize(e,t){this.materialBokeh.uniforms.aspect.value=e/t,this._renderTargetDepth.setSize(e,t)}dispose(){this._renderTargetDepth.dispose(),this._materialDepth.dispose(),this.materialBokeh.dispose(),this._fsQuad.dispose()}},A={name:`OutputShader`,uniforms:{tDiffuse:{value:null},toneMappingExposure:{value:1}},vertexShader:`
		precision highp float;

		uniform mat4 modelViewMatrix;
		uniform mat4 projectionMatrix;

		attribute vec3 position;
		attribute vec2 uv;

		varying vec2 vUv;

		void main() {

			vUv = uv;
			gl_Position = projectionMatrix * modelViewMatrix * vec4( position, 1.0 );

		}`,fragmentShader:`

		precision highp float;

		uniform sampler2D tDiffuse;

		#include <tonemapping_pars_fragment>
		#include <colorspace_pars_fragment>

		varying vec2 vUv;

		void main() {

			gl_FragColor = texture2D( tDiffuse, vUv );

			// tone mapping

			#ifdef LINEAR_TONE_MAPPING

				gl_FragColor.rgb = LinearToneMapping( gl_FragColor.rgb );

			#elif defined( REINHARD_TONE_MAPPING )

				gl_FragColor.rgb = ReinhardToneMapping( gl_FragColor.rgb );

			#elif defined( CINEON_TONE_MAPPING )

				gl_FragColor.rgb = CineonToneMapping( gl_FragColor.rgb );

			#elif defined( ACES_FILMIC_TONE_MAPPING )

				gl_FragColor.rgb = ACESFilmicToneMapping( gl_FragColor.rgb );

			#elif defined( AGX_TONE_MAPPING )

				gl_FragColor.rgb = AgXToneMapping( gl_FragColor.rgb );

			#elif defined( NEUTRAL_TONE_MAPPING )

				gl_FragColor.rgb = NeutralToneMapping( gl_FragColor.rgb );

			#elif defined( CUSTOM_TONE_MAPPING )

				gl_FragColor.rgb = CustomToneMapping( gl_FragColor.rgb );

			#endif

			// color space

			#ifdef SRGB_TRANSFER

				gl_FragColor = sRGBTransferOETF( gl_FragColor );

			#endif

		}`},it=class extends C{constructor(){super(),this.isOutputPass=!0,this.uniforms=u.clone(A.uniforms),this.material=new g({name:A.name,uniforms:this.uniforms,vertexShader:A.vertexShader,fragmentShader:A.fragmentShader}),this._fsQuad=new E(this.material),this._outputColorSpace=null,this._toneMapping=null}render(e,t,n){this.uniforms.tDiffuse.value=n.texture,this.uniforms.toneMappingExposure.value=e.toneMappingExposure,(this._outputColorSpace!==e.outputColorSpace||this._toneMapping!==e.toneMapping)&&(this._outputColorSpace=e.outputColorSpace,this._toneMapping=e.toneMapping,this.material.defines={},m.getTransfer(this._outputColorSpace)===`srgb`&&(this.material.defines.SRGB_TRANSFER=``),this._toneMapping===1?this.material.defines.LINEAR_TONE_MAPPING=``:this._toneMapping===2?this.material.defines.REINHARD_TONE_MAPPING=``:this._toneMapping===3?this.material.defines.CINEON_TONE_MAPPING=``:this._toneMapping===4?this.material.defines.ACES_FILMIC_TONE_MAPPING=``:this._toneMapping===6?this.material.defines.AGX_TONE_MAPPING=``:this._toneMapping===7?this.material.defines.NEUTRAL_TONE_MAPPING=``:this._toneMapping===5&&(this.material.defines.CUSTOM_TONE_MAPPING=``),this.material.needsUpdate=!0),this.renderToScreen===!0?(e.setRenderTarget(null),this._fsQuad.render(e)):(e.setRenderTarget(t),this.clear&&e.clear(e.autoClearColor,e.autoClearDepth,e.autoClearStencil),this._fsQuad.render(e))}dispose(){this.material.dispose(),this._fsQuad.dispose()}},j=105,M=68,N=14,at=`
#include <common>
varying vec2 vUv;
uniform sampler2D tColor;
uniform sampler2D tDepth;
uniform float maxblur;
uniform float aperture;
uniform float nearClip;
uniform float farClip;
uniform float focus;
uniform float aspect;
#include <packing>
void main() {
  float viewZ = perspectiveDepthToViewZ( unpackRGBAToDepth( texture2D( tDepth, vUv ) ), nearClip, farClip );
  vec2 blur = vec2( 1.0, aspect ) * clamp( ( focus + viewZ ) * aperture, -maxblur, maxblur );
  vec4 col = texture2D( tColor, vUv );
  for ( int i = 0; i < 6; i ++ ) {
    float a = float( i ) * 1.0471976;
    col += texture2D( tColor, vUv + vec2( cos( a ), sin( a ) ) * blur * 0.42 );
    col += texture2D( tColor, vUv + vec2( cos( a + 0.5236 ), sin( a + 0.5236 ) ) * blur * 0.21 );
  }
  gl_FragColor = vec4( col.rgb / 13.0, 1.0 );
}`,ot=`#0b0b0c`;function st(){let e=document.createElement(`canvas`);e.width=1862,e.height=1344;let t=e.getContext(`2d`);t.fillStyle=`#0a2618`,t.fillRect(0,0,e.width,e.height),t.save(),t.translate(196,196),t.scale(N,N);for(let e=0;e<20;e++)t.fillStyle=e%2?`#0f3a26`:`#14482e`,t.fillRect(e*j/20,0,5.27,M);t.strokeStyle=`rgba(232,244,255,.92)`,t.fillStyle=`rgba(232,244,255,.92)`,t.lineWidth=.2,t.strokeRect(0,0,j,M),t.beginPath(),t.moveTo(j/2,0),t.lineTo(j/2,M),t.stroke(),t.beginPath(),t.arc(j/2,M/2,9.15,0,7),t.stroke(),t.beginPath(),t.arc(j/2,M/2,.4,0,7),t.fill();for(let e of[0,1])t.save(),e&&(t.translate(j,0),t.scale(-1,1)),t.strokeRect(0,13.84,16.5,40.32),t.strokeRect(0,24.84,5.5,18.32),t.strokeRect(-2,30.34,2,7.32),t.beginPath(),t.arc(11,34,9.15,-.93,.93),t.stroke(),t.beginPath(),t.arc(11,34,.35,0,7),t.fill(),t.restore();t.restore();let n=e.width/2,r=e.height/2,i=t.createRadialGradient(n,r,e.height*.12,n,r,e.width*.56);i.addColorStop(0,`rgba(11,11,12,0)`),i.addColorStop(.66,`rgba(11,11,12,.3)`),i.addColorStop(1,ot),t.fillStyle=i,t.fillRect(0,0,e.width,e.height);let a=new f(e);return a.colorSpace=s,a.anisotropy=8,a}function ct(e=0){let t=document.createElement(`canvas`);t.width=t.height=128;let n=t.getContext(`2d`),r=n.createRadialGradient(64,64,64*e,64,64,64);return r.addColorStop(0,`rgba(255,255,255,1)`),r.addColorStop(.35,`rgba(255,255,255,.35)`),r.addColorStop(1,`rgba(255,255,255,0)`),n.fillStyle=r,n.fillRect(0,0,128,128),new f(t)}function lt(e){let t=e.getExtension(`WEBGL_debug_renderer_info`),n=t?String(e.getParameter(t.UNMASKED_RENDERER_WEBGL)):``;return/swiftshader|llvmpipe|software|basic render/i.test(n)}function P(t,r,o,s,c){let u=new le({canvas:t,antialias:!0,powerPreference:`high-performance`,preserveDrawingBuffer:!1});if(lt(u.getContext()))throw u.dispose(),Error(`software renderer`);let f=new l;f.background=new v(ot);let m=new ee(30,1,1,400),h=[],g=e=>(h.push(e),e),y=new x(g(new n(133,96)),g(new p({map:g(st())})));y.rotation.x=-Math.PI/2,f.add(y),f.add(new oe(0xffffff,730136,1.5));let b=new ue(0xffffff,1.6);b.position.set(-30,60,40),f.add(b);let S=g(ct()),de=g(new se(.5,1.05,6,14)),C=g(new ae(.95,1.2,40)),w=g(new n(1,1)),T=r[0],E=T.players.length,D=T.players.map(e=>{let t=new v(o[e.team]),n=new ne,r=new x(de,g(new d({color:t,emissive:t,emissiveIntensity:.32,roughness:.55})));r.position.y=1.03;let i=new x(C,g(new p({color:t,transparent:!0,opacity:.95,depthWrite:!1})));i.rotation.x=-Math.PI/2,i.position.y=.04;let a=new x(w,g(new p({map:S,color:t,transparent:!0,opacity:.34,blending:2,depthWrite:!1})));a.rotation.x=-Math.PI/2,a.position.y=.03,a.scale.setScalar(6.5),n.add(a,i,r),n.position.set(e.x-j/2,0,e.y-M/2),f.add(n);let s=g(new ie),c=new Float32Array(42),l=new Float32Array(42);for(let e=0;e<14;e++){c.set([n.position.x,.06,n.position.z],e*3);let r=(1-e/13)**2*.7;l.set([t.r*r,t.g*r,t.b*r],e*3)}s.setAttribute(`position`,new ce(c,3)),s.setAttribute(`color`,new ce(l,3));let u=new re(s,g(new te({vertexColors:!0,blending:2,transparent:!0,depthWrite:!1})));return u.frustumCulled=!1,f.add(u),{group:n,points:c,geometry:s,id:e.id}}),O=new ne,et=new x(g(new a(.42,20,14)),g(new p({color:0xffffff})));et.position.y=.42;let k=new x(w,g(new p({map:S,color:0xffffff,transparent:!0,opacity:.55,blending:2,depthWrite:!1})));k.rotation.x=-Math.PI/2,k.position.y=.05,k.scale.setScalar(7),O.add(k,et),O.position.set(T.ball.x-j/2,0,T.ball.y-M/2),f.add(O);let A=s.map(e=>D.findIndex(t=>t.id===e)).filter(e=>e>=0),N=new v(0xffb020),P=new x(w,g(new p({color:N,transparent:!0,opacity:.95,depthWrite:!1})));P.rotation.x=-Math.PI/2,P.position.y=.07;let F=A.map(()=>{let e=new x(g(new ae(1.5,1.78,48)),g(new p({color:N,transparent:!0,opacity:.95,depthWrite:!1})));return e.rotation.x=-Math.PI/2,e.position.y=.08,f.add(e),e});A.length===2&&f.add(P);let I,L;try{(I=new tt(u,new i(4,4,{samples:4,type:_}))).addPass(new nt(f,m)),L=new rt(f,m,{focus:80,aperture:17e-5,maxblur:.008}),L.materialBokeh.fragmentShader=at,I.addPass(L),I.addPass(new it)}catch{I=void 0}let R=0,z=0,B=!1,V=0,H=0,ut=0,dt=0,U=0,W=[];function en(){let e=t.clientWidth,n=t.clientHeight;if(!e||!n||e===R&&n===z)return;R=e,z=n;let r=Math.min(devicePixelRatio||1,V?e<700?1.5:1:e<700?2:1.5);u.setPixelRatio(r),u.setSize(e,n,!1),I?.setSize(Math.round(e*r),Math.round(n*r)),m.aspect=e/n,B=m.aspect<.9,m.fov=B?50:32,m.updateProjectionMatrix(),L&&(L.uniforms.aspect.value=m.aspect)}let G={x:0,y:0,sx:0,sy:0},tn=e=>{G.x=e.clientX/innerWidth-.5,G.y=e.clientY/innerHeight-.5};addEventListener(`pointermove`,tn,{passive:!0});let nn=new e,K=new e(0,0,2),q=new e,J=0,rn=0,Y=0,an=0,X=0,Z=0,Q=0,on=!1,sn=!1,cn=!0,ln=``;function un(e){if(X=0,sn)return;if(!cn||document.hidden){Y=0;return}X=requestAnimationFrame(un),en();let t=Y?Math.min(.05,(e-Y)/1e3):0;if(Y&&++Z>20&&Z<=110&&(W.push(e-Y),Z===110)){let e=W.sort((e,t)=>e-t).slice(0,72).reduce((e,t)=>e+t,0)/72;if(W.length=0,V===1&&e>H*.85){if(V=0,R=0,H>45){Q=1,c.weak();return}}else if(e>19&&V<2)H=e,V++,Z=0,R=0;else if(e>30){Q=1,c.weak();return}}if(Y=e,e-ut<140&&t){if((U=U?U*.75+t*250:t*1e3)>21&&e-dt<120)return}else U=0;dt=e,rn+=t;let n=rn*10,i=Math.floor(n)%r.length,a=r[i],o=r[i+1]||a,s=n-Math.floor(n),l=1-Math.exp(-t*16);for(let e=0;e<E;e++){let t=a.players[e],n=o.players[e],r=D[e].group;r.position.x+=(t.x+(n.x-t.x)*s-j/2-r.position.x)*l,r.position.z+=(t.y+(n.y-t.y)*s-M/2-r.position.z)*l}if(O.position.x+=(a.ball.x+(o.ball.x-a.ball.x)*s-j/2-O.position.x)*l,O.position.z+=(a.ball.y+(o.ball.y-a.ball.y)*s-M/2-O.position.z)*l,(an+=t)>.07){an=0;for(let e of D)e.points.copyWithin(3,0,39),e.points[0]=e.group.position.x,e.points[2]=e.group.position.z,e.geometry.attributes.position.needsUpdate=!0}a.clock!==ln&&c.clock(ln=a.clock);let d=e/1e3;G.sx+=(G.x-G.sx)*.04,G.sy+=(G.y-G.sy)*.04;let ee=B?.85:.42;nn.set(O.position.x*ee,0,O.position.z*(B?.5:.12)),K.lerp(nn,1-Math.exp(-t*.9));let te=J*J;if(m.position.set(K.x*.8+Math.sin(d*.08)*5+G.sx*7,(B?46:37)+Math.sin(d*.06)*1.6+te*46-G.sy*3,K.z+(B?54:69)+Math.cos(d*.07)*3-te*44),m.lookAt(K.x,0,K.z+(B?6:8)),L&&(L.uniforms.focus.value=m.position.distanceTo(q.set(K.x,0,K.z))),A.length===2){let e=D[A[0]].group.position,t=D[A[1]].group.position,n=Math.hypot(e.x-t.x,e.z-t.z);P.position.set((e.x+t.x)/2,.07,(e.z+t.z)/2),P.scale.set(Math.max(.01,n-3.3),.3,1),P.rotation.z=-Math.atan2(t.z-e.z,t.x-e.x);let r=1+Math.sin(d*3.2)*.06;F[0].position.set(e.x,.08,e.z),F[0].scale.setScalar(r),F[1].position.set(t.x,.08,t.z),F[1].scale.setScalar(r),q.set(P.position.x,2.4,P.position.z).project(m);let i=q.z<1&&Math.abs(q.x)<.96&&Math.abs(q.y)<.96;c.label((q.x+1)/2*R,(1-q.y)/2*z,n.toFixed(1)+` m`,i)}I&&V<2?I.render():u.render(f,m),!on&&Z>2&&(on=!0,c.ready())}let $=()=>{X||sn||Q||(X=requestAnimationFrame(un))},dn=new IntersectionObserver(([e])=>{cn=e.isIntersecting,$()});return dn.observe(t),document.addEventListener(`visibilitychange`,$),$(),{scroll(e){e!==J&&(ut=performance.now()),J=e},tier:()=>Q?3:V,dispose(){sn=!0,cancelAnimationFrame(X),dn.disconnect(),document.removeEventListener(`visibilitychange`,$),removeEventListener(`pointermove`,tn),h.forEach(e=>e.dispose()),I?.dispose(),u.dispose()}}}export{P as createHero,lt as software};