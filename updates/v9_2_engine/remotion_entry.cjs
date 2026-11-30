// Original Remotion composition over original Three.js frames; evaluation only.
const React=require('react');
const {registerRoot,Composition,AbsoluteFill,Img,staticFile,useCurrentFrame,interpolate}=require('remotion');
function Motion(){
 const frame=useCurrentFrame(); const opacity=interpolate(frame,[0,5],[0,1],{extrapolateRight:'clamp'});
 const img='frame-'+String(frame).padStart(6,'0')+'.png';
 return React.createElement(AbsoluteFill,{style:{background:'#050a18'}},
  React.createElement(Img,{src:staticFile(img),style:{width:'100%',height:'100%'}}),
  React.createElement('div',{style:{position:'absolute',left:24,top:24,color:'white',fontFamily:'sans-serif',fontWeight:'bold',fontSize:25,opacity}},'THE SHAPE OF MOTION'));
}
function Root(){return React.createElement(Composition,{id:'ThreeOverlay',component:Motion,durationInFrames:12,fps:30,width:360,height:640});}
registerRoot(Root);
