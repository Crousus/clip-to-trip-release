import { NextResponse } from "next/server"
import { paginateListObjectsV2 } from "@aws-sdk/client-s3"
import { s3, bucketName } from "@/lib/s3"

export async function GET(
  request: Request,
  context: { params: Promise<{ path: string[] }> }
) {
  const { path } = await context.params

  if (!path || path.length === 0) {
    return NextResponse.json({ error: "path is required" }, { status: 400 })
  }

  try {
    const rawPrefix = `video_original/${path.join("/")}`
    const prefix = rawPrefix.endsWith("/") ? rawPrefix : `${rawPrefix}/`

    const videoFiles: string[] = []
    for await (const page of paginateListObjectsV2(
      { client: s3 },
      { Bucket: bucketName, Prefix: prefix }
    )) {
      for (const obj of page.Contents ?? []) {
        const name = obj.Key?.replace(prefix, "")
        if (name && !name.endsWith("/")) videoFiles.push(name)
      }
    }

    return NextResponse.json(videoFiles)
  } catch (error) {
    console.error("Failed to list videos from S3:", error)
    return NextResponse.json({ error: "Failed to list videos" }, { status: 500 })
  }
}
