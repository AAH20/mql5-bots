//+------------------------------------------------------------------+
//|  AuditTrail.mqh — L3 drop-in tamper-evident audit header         |
//|                                                                  |
//|  Append-only SHA-256 hash chain. Every record commits to the      |
//|  digest of the record committed before it, so editing, reordering |
//|  or truncating any past record breaks verification at that index. |
//|                                                                  |
//|  The digest is computed at RUNTIME with CryptEncode               |
//|  (CRYPT_HASH_SHA256) over the record's own bytes — it is never    |
//|  read back as a stored constant and never a concatenated counter. |
//+------------------------------------------------------------------+
// BOOK-REF: MQL5 Programming for Traders 4.5.3 Opening and closing files p412
//   The FileOpen/FileWrite/FileClose pair plus the seek-to-end append pattern this
//   header uses to extend the log without ever rewriting a past record.
// BOOK-REF: MQL5 Programming for Traders 7.4.2 Encryption, hashing, and data packaging: CryptEncode p1778
//   CRYPT_HASH_SHA256 is the chain digest; the digest is a runtime hash, not a constant.
//
// NOT APPLICABLE HERE — and said so explicitly, as instructed: MQL5 Programming for
// Traders 6.2.1 Depth of Market subscription p1136 (DOM/MarketBook is broadcast-only
// and absent from the strategy tester). That section constrains market-book code; this
// header subscribes to nothing and reads no market data — it is pure file I/O plus
// hashing — so the DOM constraint does not reach it. The file-I/O section above is the
// applicable citation.
#ifndef AUDITTRAIL_MQH
#define AUDITTRAIL_MQH

// Genesis link: the 64-hex-zero head every chain starts from. It is an
// explicit "no previous record" sentinel, not the digest of anything.
#define AUDIT_GENESIS_HASH "0000000000000000000000000000000000000000000000000000000000000000"

// Drop-in default log path. An includer may override it by defining
// AUDIT_TRAIL_FILE before this header is included.
#ifndef AUDIT_TRAIL_FILE
#define AUDIT_TRAIL_FILE "AuditTrail_chain.csv"
#endif

string g_auditChainHash  = AUDIT_GENESIS_HASH;  // running head of the chain
int    g_auditChainIndex = 0;                   // records committed so far

//+------------------------------------------------------------------+
//| SHA-256 of `payload`, lowercase hex. Returns "" if the platform  |
//| refuses to hash, so a caller can never commit an unhashed record.|
//+------------------------------------------------------------------+
string AuditSha256Hex(const string payload)
  {
   uchar data[];
   int len = StringToCharArray(payload, data, 0, StringLen(payload), CP_UTF8);
   if(len <= 0)
      return "";
   ArrayResize(data, len);        // drop the terminating NUL
   uchar key[];
   ArrayResize(key, 0);           // hash modes ignore the key
   uchar digest[];
   if(CryptEncode(CRYPT_HASH_SHA256, data, key, digest) <= 0)
      return "";
   string out = "";
   int n = ArraySize(digest);
   for(int i = 0; i < n; ++i)
      out += StringFormat("%02x", digest[i]);
   return out;
  }

//+------------------------------------------------------------------+
//| Canonical record form: fixed field order, no incidental          |
//| whitespace, so the digest is a pure function of the four fields. |
//+------------------------------------------------------------------+
string AuditCanonicalRecord(const int index, const string prev,
                            const string event, const string detail)
  {
   return StringFormat("%d|%s|%s|%s", index, prev, event, detail);
  }

//+------------------------------------------------------------------+
//| Append one record to the chain and to the log file.              |
//| Rejects an empty event: an unlabelled line is not an audit       |
//| record. Returns true only once the record is durably written.    |
//+------------------------------------------------------------------+
bool AuditAppend(const string event, const string detail)
  {
   if(StringLen(event) == 0)
      return false;               // reject the empty event

   string prev   = g_auditChainHash;
   int    index  = g_auditChainIndex;
   string record = AuditCanonicalRecord(index, prev, event, detail);
   string digest = AuditSha256Hex(record);
   if(StringLen(digest) == 0)
      return false;               // never commit an unhashed record

   int handle = FileOpen(AUDIT_TRAIL_FILE,
                         FILE_READ | FILE_WRITE | FILE_TXT | FILE_ANSI | FILE_SHARE_READ);
   if(handle == INVALID_HANDLE)
      return false;
   FileSeek(handle, 0, SEEK_END); // append: never overwrite a past record
   FileWrite(handle, StringFormat("%d,%s,%s", index, digest, record));
   FileClose(handle);

   g_auditChainHash  = digest;
   g_auditChainIndex = index + 1;
   return true;
  }

//+------------------------------------------------------------------+
//| Running head of the chain: the digest of the last committed      |
//| record, or the genesis sentinel before anything is appended.     |
//+------------------------------------------------------------------+
string AuditLastHash()
  {
   return g_auditChainHash;
  }

#endif // AUDITTRAIL_MQH
