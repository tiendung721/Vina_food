/* SHA-256 for identity comparison in PAD's synchronous browser-script action. */
function collectorIdentityHash(value) {
  const bytes = new TextEncoder().encode(value);
  const words = [], constants = [], initial = [];
  for (let n=2;constants.length<64;n++) {
    let prime=true;
    for (let d=2;d*d<=n;d++) if (n%d===0) {prime=false;break;}
    if (prime) {
      if (initial.length<8) initial.push((Math.sqrt(n)%1*4294967296)|0);
      constants.push((Math.cbrt(n)%1*4294967296)|0);
    }
  }
  for (let i=0;i<bytes.length;i++) words[i>>2]=(words[i>>2]||0)|(bytes[i]<<(24-i%4*8));
  words[bytes.length>>2]=(words[bytes.length>>2]||0)|(0x80<<(24-bytes.length%4*8));
  const count=((bytes.length+8)>>6)+1;
  words[count*16-2]=Math.floor(bytes.length*8/4294967296);
  words[count*16-1]=bytes.length*8;
  const rotate=(x,n)=>(x>>>n)|(x<<(32-n));
  let hash=initial.slice();
  for (let block=0;block<count;block++) {
    const w=[];
    for (let i=0;i<64;i++) {
      if (i<16) w[i]=words[block*16+i]||0;
      else {
        const x=w[i-15],y=w[i-2];
        w[i]=(w[i-16]+(rotate(x,7)^rotate(x,18)^(x>>>3))+w[i-7]+(rotate(y,17)^rotate(y,19)^(y>>>10)))|0;
      }
    }
    let [a,b,c,d,e,f,g,h]=hash;
    for (let i=0;i<64;i++) {
      const t1=(h+(rotate(e,6)^rotate(e,11)^rotate(e,25))+((e&f)^(~e&g))+constants[i]+w[i])|0;
      const t2=((rotate(a,2)^rotate(a,13)^rotate(a,22))+((a&b)^(a&c)^(b&c)))|0;
      [h,g,f,e,d,c,b,a]=[g,f,e,(d+t1)|0,c,b,a,(t1+t2)|0];
    }
    hash=hash.map((x,i)=>(x+[a,b,c,d,e,f,g,h][i])|0);
  }
  return hash.map(x=>(x>>>0).toString(16).padStart(8,'0')).join('');
}
