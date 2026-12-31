#!/usr/bin/env bash
# Builds the probe and compares it with the system OpenSSL, both ways. Run from this directory.
blood build spike_app.main -o ./sp || exit 1
mkdir -p t
set -u; cd t; B=../sp; ok=0; bad=0
chk(){ if [ "$2" = "$3" ]; then ok=$((ok+1)); else bad=$((bad+1)); echo "BAD $1"; fi; }
h(){ sha256sum "$1" | cut -c1-64; }
printf 'thirty-two byte secret payload!!' > m; head -c 64 /dev/urandom > m64
for b in 2048 3072 4096; do
 openssl genrsa -traditional $b > k$b.pem 2>/dev/null
 openssl rsa -in k$b.pem -traditional -outform DER -out k$b.der 2>/dev/null
 openssl rsa -in k$b.pem -RSAPublicKey_out -outform DER -out p$b.der 2>/dev/null
 openssl rsa -in k$b.pem -pubout -out p$b.pem 2>/dev/null
 for x in 1 256; do
  O="-pkeyopt rsa_padding_mode:oaep -pkeyopt rsa_oaep_md:sha$x -pkeyopt rsa_mgf1_md:sha$x"
  $B enc$x p$b.der m > c && openssl pkeyutl -decrypt -inkey k$b.pem $O -in c -out d; chk "blood->openssl $b sha$x" "$(h d)" "$(h m)"
  openssl pkeyutl -encrypt -pubin -inkey p$b.pem $O -in m -out c && $B dec$x k$b.der c > d; chk "openssl->blood $b sha$x" "$(h d)" "$(h m)"
  y=1; [ $x = 1 ] && y=256
  $B dec$y k$b.der c > d 2>e; chk "wrong hash $b" "$?$(cat e)" "1FAILED"
 done
 $B sign k$b.der m > s; openssl dgst -sha256 -verify p$b.pem -signature s m >/dev/null; chk "sign $b" $? 0
done
head -c 256 /dev/zero > z; $B dec1 k2048.der z >/dev/null 2>e; chk zero "$?$(cat e)" 1FAILED
head -c 300 /dev/zero > big; $B enc1 p2048.der big >/dev/null 2>e; chk toolong "$?$(cat e)" 1FAILED
$B dec1 m c >/dev/null 2>e; chk badkey "$?$(cat e)" 1FAILED
for n in 16 32; do head -c $n /dev/urandom > ck; K=$(od -An -v -tx1 ck | tr -d ' \n'); IV=07070707070707070707070707070707
 openssl enc -aes-$((n*8))-cbc -nopad -K $K -iv $IV -in m64 -out c1; $B cbce ck m64 > c2; chk "cbc enc $n" "$(h c1)" "$(h c2)"
 $B cbcd ck c1 > d; chk "cbc dec $n" "$(h d)" "$(h m64)"
done
head -c 17 m64 > odd; $B cbce ck odd > /dev/null 2>e; chk odd "$?$(cat e)" 1FAILED
chk "crypto.awslc hmac" "$($B hmac)" "$(printf msg | openssl dgst -sha256 -hmac key | awk '{print $2}')"
echo "ok=$ok bad=$bad"
[ $bad = 0 ]
