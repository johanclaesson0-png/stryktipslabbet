// V177: authenticated envelope; no external dependencies, no plaintext on disk.
import {createPublicKey,generateKeyPairSync,randomBytes,createCipheriv,createDecipheriv,publicEncrypt,privateDecrypt,createHash,constants} from 'node:crypto';
import {readFileSync,writeFileSync} from 'node:fs';
import assert from 'node:assert/strict';
const SCHEMA='v177-private-facts-envelope-v1',AAD=Buffer.from(SCHEMA);
function recipient(raw){
 if(typeof raw!=='string'||raw.length>2048||!/^[A-Za-z0-9+/]+={0,2}$/.test(raw))throw Error('recipient');
 const bytes=Buffer.from(raw,'base64');
 if(bytes.toString('base64')!==raw)throw Error('encoding');
 const key=createPublicKey({key:bytes,type:'spki',format:'der'});
 if(key.asymmetricKeyType!=='rsa'||![3072,4096].includes(key.asymmetricKeyDetails.modulusLength)||key.asymmetricKeyDetails.publicExponent!==65537n)throw Error('key');
 return {key,fingerprint:createHash('sha256').update(bytes).digest('hex')};
}
function seal(raw,publicKey){
 if(!Buffer.isBuffer(raw)||!raw.length||raw.length>500000)throw Error('size');
 const {key,fingerprint}=recipient(publicKey),aes=randomBytes(32),iv=randomBytes(12);
 try{
  const cipher=createCipheriv('aes-256-gcm',aes,iv);cipher.setAAD(AAD);
  const ciphertext=Buffer.concat([cipher.update(raw),cipher.final(),cipher.getAuthTag()]);
  const wrapped=publicEncrypt({key,padding:constants.RSA_PKCS1_OAEP_PADDING,oaepHash:'sha256'},aes);
  return {schema:SCHEMA,recipient_sha256:fingerprint,iv:iv.toString('base64'),wrapped_key:wrapped.toString('base64'),ciphertext:ciphertext.toString('base64')};
 }finally{aes.fill(0);}
}
function selftest(){
 const a=generateKeyPairSync('rsa',{modulusLength:3072}),b=generateKeyPairSync('rsa',{modulusLength:3072});
 const raw=Buffer.from('synthetic private report test'),pub=a.publicKey.export({type:'spki',format:'der'}).toString('base64'),env=seal(raw,pub);
 function open(e,k){
  const aes=privateDecrypt({key:k,padding:constants.RSA_PKCS1_OAEP_PADDING,oaepHash:'sha256'},Buffer.from(e.wrapped_key,'base64'));
  const all=Buffer.from(e.ciphertext,'base64'),d=createDecipheriv('aes-256-gcm',aes,Buffer.from(e.iv,'base64'));d.setAAD(AAD);d.setAuthTag(all.subarray(-16));
  return Buffer.concat([d.update(all.subarray(0,-16)),d.final()]);
 }
 assert.deepEqual(open(env,a.privateKey),raw);
 assert.throws(()=>open(env,b.privateKey));
 const bad=Buffer.from(env.ciphertext,'base64');bad[0]^=1;assert.throws(()=>open({...env,ciphertext:bad.toString('base64')},a.privateKey));
 assert(!JSON.stringify(env).includes(raw.toString()));assert.notEqual(seal(raw,pub).iv,env.iv);
 assert.throws(()=>recipient('not a key'));console.log('V177 synthetic authenticated-encryption roundtrip: OK');
}
try{
 if(process.argv[2]==='--selftest')selftest();
 else if(process.argv[2]==='--validate')recipient(process.env.RECIPIENT_PUBLIC_KEY);
 else if(process.argv[2]==='--seal'){
  const target=process.argv[3];if(!target)throw Error('target');
  const raw=readFileSync(0);
  try{writeFileSync(target,JSON.stringify(seal(raw,process.env.RECIPIENT_PUBLIC_KEY)),{flag:'wx',mode:0o600});}finally{raw.fill(0);}
 }else throw Error('mode');
}catch{console.error('V177 encryption validation failed; no report values logged.');process.exitCode=1;}
