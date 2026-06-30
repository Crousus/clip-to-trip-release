// Move zurich images from images/{place_id}/* to images/zurich/{place_id}/* in the GCS bucket.
// Copies, verifies, then deletes sources. Bucket comes from GCS_BUCKET_NAME.

const { MongoClient } = require('mongodb');
const { Storage } = require('@google-cloud/storage');
const fs = require('fs');
const path = require('path');

require('fs').readFileSync('.env.local', 'utf8').split('\n').forEach(line => {
  const m = line.match(/^([A-Z_]+)=['"]?(.+?)['"]?$/);
  if (m && !process.env[m[1]]) process.env[m[1]] = m[2];
});

const uri = process.env.MONGODB_URI || `mongodb://${process.env.MONGO_USERNAME}:${process.env.MONGO_PASSWORD}@${process.env.MONGO_HOST}:${process.env.MONGO_PORT}/${process.env.MONGO_DATABASE}?authSource=admin`;
const storage = new Storage({ keyFilename: './google-credentials.json' });
const bucket = storage.bucket(process.env.GCS_BUCKET_NAME || 'your-gcs-bucket-name');

const DRY_RUN = process.argv.includes('--dry-run');
const SKIP_DELETE = process.argv.includes('--skip-delete');
const CONCURRENCY = 32;

async function pool(items, worker, concurrency) {
  const results = [];
  let i = 0;
  await Promise.all(Array.from({ length: concurrency }, async () => {
    while (i < items.length) {
      const idx = i++;
      results[idx] = await worker(items[idx], idx);
    }
  }));
  return results;
}

(async () => {
  const client = new MongoClient(uri);
  await client.connect();
  const db = client.db(process.env.MONGO_DATABASE);
  const ids = await db.collection('places_zurich').distinct('location_enrichment.google_place_id', {
    'location_enrichment.google_place_id': { $exists: true, $ne: null },
  });
  await client.close();
  console.log(`zurich place ids: ${ids.length}${DRY_RUN ? ' [DRY RUN]' : ''}`);

  let totalCopied = 0, totalSkipped = 0, totalMissing = 0, totalDeleted = 0, totalFailed = 0;
  const failures = [];

  await pool(ids, async (id) => {
    const srcPrefix = `images/${id}/`;
    const dstPrefix = `images/zurich/${id}/`;
    const [srcFiles] = await bucket.getFiles({ prefix: srcPrefix });
    if (srcFiles.length === 0) { totalMissing++; return; }

    for (const file of srcFiles) {
      const name = file.name.slice(srcPrefix.length);
      if (!name) continue;
      const dstName = `${dstPrefix}${name}`;
      try {
        const dstFile = bucket.file(dstName);
        const [exists] = await dstFile.exists();
        if (exists) { totalSkipped++; }
        else if (DRY_RUN) { totalCopied++; }
        else { await file.copy(dstFile); totalCopied++; }
      } catch (e) {
        totalFailed++;
        failures.push({ src: file.name, dst: dstName, err: e.message });
      }
    }
  }, CONCURRENCY);

  console.log(`copy phase: copied=${totalCopied} already-existed=${totalSkipped} missing-prefix-ids=${totalMissing} failed=${totalFailed}`);
  if (failures.length) {
    console.log('failures (first 10):', failures.slice(0, 10));
    process.exit(1);
  }

  if (DRY_RUN || SKIP_DELETE) {
    console.log('skipping delete phase');
    return;
  }

  // Verify each src file exists at dst before deleting
  await pool(ids, async (id) => {
    const srcPrefix = `images/${id}/`;
    const dstPrefix = `images/zurich/${id}/`;
    const [srcFiles] = await bucket.getFiles({ prefix: srcPrefix });
    for (const file of srcFiles) {
      const name = file.name.slice(srcPrefix.length);
      if (!name) continue;
      const dstFile = bucket.file(`${dstPrefix}${name}`);
      const [exists] = await dstFile.exists();
      if (!exists) {
        totalFailed++;
        failures.push({ msg: 'dst missing before delete', src: file.name });
        continue;
      }
      try { await file.delete(); totalDeleted++; }
      catch (e) { totalFailed++; failures.push({ src: file.name, err: e.message }); }
    }
  }, CONCURRENCY);

  console.log(`delete phase: deleted=${totalDeleted} failed=${totalFailed}`);
  if (failures.length) {
    console.log('failures (first 10):', failures.slice(0, 10));
    process.exit(1);
  }
})().catch(e => { console.error(e); process.exit(1); });
