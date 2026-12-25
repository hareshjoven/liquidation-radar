// Opens drand-locked envelopes in the browser. Same maths as radar/timelock.py.
const opener=(()=>{
const P=0x1A0111EA397FE69A4B1BA7B6434BACD764774B84F38512BF6730D2A0F6B0F6241EABFFFEB153FFFFB9FEFFFFFFFFAAABn,X=0xD201000000010000n,XB=X.toString(2).slice(1);
const m=a=>(a%=P)<0n?a+P:a,pw=(a,n)=>{let r=1n;for(a=m(a);n;n>>=1n){if(n&1n)r=r*a%P;a=a*a%P}return r};
const iv=a=>{let[x,y,u,v]=[m(a),P,1n,0n];while(x>1n){const q=y/x;[x,y]=[y-q*x,x];[u,v]=[v-q*u,u]}return m(u)};
const ad=(a,b)=>[(a[0]+b[0])%P,(a[1]+b[1])%P],sb=(a,b)=>[m(a[0]-b[0]),m(a[1]-b[1])],ng=a=>[m(-a[0]),m(-a[1])],sc=(a,k)=>[a[0]*k%P,a[1]*k%P],tn=a=>[m(a[0]-a[1]),(a[0]+a[1])%P];
const ml=(a,b)=>{const x=a[0]*b[0],y=a[1]*b[1];return[m(x-y),((a[0]+a[1])*(b[0]+b[1])-x-y)%P]};
const i2=a=>{const k=iv(a[0]*a[0]+a[1]*a[1]);return[a[0]*k%P,m(-a[1]*k)]},p2=(a,n)=>{let r=[1n,0n];for(const c of n.toString(2)){r=ml(r,r);if(c=='1')r=ml(r,a)}return r};
const Z=[0n,0n],I=[1n,0n],a6=(a,b)=>a.map((v,i)=>ad(v,b[i])),s6=(a,b)=>a.map((v,i)=>sb(v,b[i])),n6=a=>a.map(ng),t6=a=>[tn(a[2]),a[0],a[1]];
const m6=(a,b)=>{const x=ml(a[0],b[0]),y=ml(a[1],b[1]),z=ml(a[2],b[2]),c=(i,j,u,v)=>sb(sb(ml(ad(a[i],a[j]),ad(b[i],b[j])),u),v);return[ad(x,tn(c(1,2,y,z))),ad(c(0,1,x,y),tn(z)),ad(c(0,2,x,z),y)]};
const i6=a=>{const x=sb(ml(a[0],a[0]),tn(ml(a[1],a[2]))),y=sb(tn(ml(a[2],a[2])),ml(a[0],a[1])),z=sb(ml(a[1],a[1]),ml(a[0],a[2])),k=i2(ad(ml(a[0],x),tn(ad(ml(a[2],y),ml(a[1],z)))));return[ml(x,k),ml(y,k),ml(z,k)]};
const M=(a,b)=>{const x=m6(a[0],b[0]),y=m6(a[1],b[1]);return[a6(x,t6(y)),s6(s6(m6(a6(a[0],a[1]),a6(b[0],b[1])),x),y)]},cj=a=>[a[0],n6(a[1])],iV=a=>{const k=i6(s6(m6(a[0],a[0]),t6(m6(a[1],a[1]))));return[m6(a[0],k),n6(m6(a[1],k))]};
const T=[0n,1n,2n,3n,4n,5n].map(k=>p2([1n,1n],k*(P-1n)/6n)),fr=a=>a.map((s,j)=>s.map((v,i)=>ml([v[0],m(-v[1])],T[2*i+j])));
const px=a=>{let r=a;for(const c of XB){r=M(r,r);if(c=='1')r=M(r,a)}return cj(r)};
const pair=(p,q)=>{let f=[[I,Z,Z],[Z,Z,Z]],[tx,ty]=q;
 const go=(sl,ox)=>{const l=[[sb(ml(sl,tx),ty),sc(ng(sl),p[0]),Z],[Z,[p[1],0n],Z]],nx=sb(sb(ml(sl,sl),tx),ox);[tx,ty]=[nx,sb(ml(sl,sb(tx,nx)),ty)];f=M(f,l)};
 for(const c of XB){f=M(f,f);go(ml(sc(ml(tx,tx),3n),i2(sc(ty,2n))),tx);if(c=='1')go(ml(sb(ty,q[1]),i2(sb(tx,q[0]))),q[0])}
 f=cj(f);f=M(cj(f),iV(f));f=M(fr(fr(f)),f);let a=M(px(f),cj(f));a=M(px(a),cj(a));const b=M(px(a),fr(a)),c=M(M(px(px(b)),fr(fr(b))),cj(b));return M(c,M(f,M(f,f)))};
const big=b=>{let s='0x';for(const v of b)s+=v.toString(16).padStart(2,'0');return BigInt(s)},H=(P-1n)/2n;
const x0=b=>{if(!(b[0]&128)||b[0]&64)throw Error('not a point');const c=b.slice(0,48);c[0]&=31;return big(c)};
const g1=b=>{const x=x0(b),y=pw(x*x*x+4n,(P+1n)/4n);if(m(y*y-x*x*x-4n))throw Error('off curve');return[x,y>H==!!(b[0]&32)?y:P-y]};
const g2=b=>{const x=[big(b.slice(48,96)),x0(b)],a=ad(ml(x,ml(x,x)),[4n,4n]),u=p2(a,(P-3n)/4n),t=ml(u,a),v=ml(ml(u,u),a),y=v[0]==P-1n&&!v[1]?[m(-t[1]),t[0]]:ml(p2(ad(I,v),H),t),z=ml(y,y);if(z[0]!=a[0]||z[1]!=a[1])throw Error('off curve');return[x,(y[1]||y[0])>H==!!(b[0]&32)?y:ng(y)]};
const sha=async b=>new Uint8Array(await crypto.subtle.digest('SHA-256',b)),xor=(a,b)=>a.map((v,i)=>v^b[i]),len=b=>new DataView(b.buffer,b.byteOffset).getUint32(0,true),vec=b=>[b.slice(8,8+len(b)),b.slice(8+len(b))];
async function unlock(lock,sig){
 let r=lock.slice(96);if(len(r)==32&&len(r.slice(40))==32)r=new Uint8Array([...r.slice(8,40),...r.slice(48)]);
 const raw=new Uint8Array(576);pair(g1(sig),g2(lock.slice(0,96))).flat(2).forEach((c,i)=>{for(let j=0;j<48;j++,c>>=8n)raw[i*48+j]=Number(c&255n)});
 const sigma=xor(r.slice(0,32),await sha(raw)),key=xor(r.slice(32,64),await sha(sigma)),[text,tail]=vec(vec(r.slice(64))[0]);
 return new Uint8Array(await crypto.subtle.decrypt({name:'AES-GCM',iv:vec(tail)[0]},await crypto.subtle.importKey('raw',key,'AES-GCM',false,['decrypt']),text))}
const rot=(v,n)=>v<<n|v>>>32-n;
function block(key,nonce,count){const w=new Uint32Array(16),d=new DataView(key.buffer,key.byteOffset),n=new DataView(nonce.buffer,nonce.byteOffset);w.set([0x61707865,0x3320646e,0x79622d32,0x6b206574]);for(let i=0;i<8;i++)w[4+i]=d.getUint32(4*i,true);w[12]=count;for(let i=0;i<3;i++)w[13+i]=n.getUint32(4*i,true);
 const s=w.slice(),q=(a,b,c,e)=>{s[a]+=s[b];s[e]=rot(s[e]^s[a],16);s[c]+=s[e];s[b]=rot(s[b]^s[c],12);s[a]+=s[b];s[e]=rot(s[e]^s[a],8);s[c]+=s[e];s[b]=rot(s[b]^s[c],7)};
 for(let i=0;i<10;i++){q(0,4,8,12);q(1,5,9,13);q(2,6,10,14);q(3,7,11,15);q(0,5,10,15);q(1,6,11,12);q(2,7,8,13);q(3,4,9,14)}
 const o=new DataView(new ArrayBuffer(64));for(let i=0;i<16;i++)o.setUint32(4*i,s[i]+w[i],true);return new Uint8Array(o.buffer)}
const little=b=>big(b.slice().reverse()),pad=n=>new Uint8Array((16-n%16)%16);
function chacha(key,nonce,sealed,aad){const text=sealed.slice(0,-16),k=block(key,nonce,0),r=little(k.slice(0,16))&0x0ffffffc0ffffffc0ffffffc0fffffffn,q=(1n<<130n)-5n,size=new Uint8Array(16);new DataView(size.buffer).setUint32(0,aad.length,true);new DataView(size.buffer).setUint32(8,text.length,true);
 const all=new Uint8Array([...aad,...pad(aad.length),...text,...pad(text.length),...size]);let a=0n;for(let i=0;i<all.length;i+=16)a=(a+little(all.slice(i,i+16))+(1n<<128n))*r%q;
 if((a+little(k.slice(16,32)))%(1n<<128n)!=little(sealed.slice(-16)))throw Error('seal broken');
 for(let i=0;i<text.length;i+=64){const b=block(key,nonce,1+i/64);for(let j=i;j<Math.min(i+64,text.length);j++)text[j]^=b[j-i]}return text}
const hex=s=>Uint8Array.from(s.match(/../g)||[],h=>parseInt(h,16)),b64=s=>Uint8Array.from(atob(s),c=>c.charCodeAt(0)),say=new TextDecoder;
// e: one saved envelope. The seal only opens if it was made by this miner for this round.
async function open(e,sig){const k=hex(say.decode(await unlock(b64(e.lock),hex(sig))));if(k.length!=64)throw Error('wrong key');
 const bound=await sha(new Uint8Array([...new TextEncoder().encode(`${e.hk}:${e.round}:`),...hex(e.owner),58,...hex(e.pke)]));
 return JSON.parse(say.decode(chacha(k.slice(32),b64(e.nonce),b64(e.text),bound)))}
return{open,unlock,chacha,hex}})();
