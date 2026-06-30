import { S3Client } from "@aws-sdk/client-s3"

if (!process.env.S3_BUCKET_NAME) {
  throw new Error("S3_BUCKET_NAME environment variable is not set.")
}
if (!process.env.S3_ENDPOINT) {
  throw new Error("S3_ENDPOINT environment variable is not set.")
}

export const bucketName = process.env.S3_BUCKET_NAME

export const s3 = new S3Client({
  endpoint: process.env.S3_ENDPOINT,
  region: process.env.S3_REGION ?? "us-east-1",
  forcePathStyle: true,
  // SeaweedFS S3 is configured for anonymous access; the SDK still requires
  // some credential object, so pass dummy values it can sign requests with.
  credentials: {
    accessKeyId: process.env.S3_ACCESS_KEY_ID ?? "anonymous",
    secretAccessKey: process.env.S3_SECRET_ACCESS_KEY ?? "anonymous",
  },
})
