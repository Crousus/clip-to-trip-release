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
    // Path can be:
    // - [place_id] for Korea
    // - [country, place_id] for other countries
    const videoId = path.join("/")
    const prefix = `images/${videoId}/`

    const imageNames: string[] = []
    for await (const page of paginateListObjectsV2(
      { client: s3 },
      { Bucket: bucketName, Prefix: prefix }
    )) {
      for (const obj of page.Contents ?? []) {
        const name = obj.Key?.split("/").pop()
        if (name && name.length > 0) imageNames.push(name)
      }
    }

    return NextResponse.json(imageNames)
  } catch (error) {
    console.error("Failed to list images from S3:", error)
    return NextResponse.json({ error: "Failed to list images" }, { status: 500 })
  }
}
