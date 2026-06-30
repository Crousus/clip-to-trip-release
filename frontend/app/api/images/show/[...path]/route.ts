import { NextResponse } from "next/server"
import { GetObjectCommand, NoSuchKey } from "@aws-sdk/client-s3"
import { Readable } from "stream"
import { s3, bucketName } from "@/lib/s3"

export async function GET(
  request: Request,
  context: { params: Promise<{ path: string[] }> }
) {
  const { path } = await context.params

  if (!path || path.length < 2) {
    return new NextResponse("Bad Request", { status: 400 })
  }

  try {
    // Path can be:
    // - [place_id, imageName] for Korea
    // - [country, place_id, imageName] for other countries
    const imageName = path[path.length - 1]
    const videoId = path.slice(0, -1).join("/")
    const filePath = `images/${videoId}/${imageName}`

    const result = await s3.send(
      new GetObjectCommand({ Bucket: bucketName, Key: filePath })
    )

    const body = result.Body as Readable
    const stream = Readable.toWeb(body) as unknown as ReadableStream

    return new NextResponse(stream, {
      headers: {
        "Content-Type": "image/jpeg",
        "Cache-Control": "public, max-age=31536000, immutable",
      },
    })
  } catch (error: any) {
    if (
      error instanceof NoSuchKey ||
      error?.name === "NoSuchKey" ||
      error?.$metadata?.httpStatusCode === 404
    ) {
      return new NextResponse("Not Found", { status: 404 })
    }
    console.error("Failed to serve image from S3:", error)
    return new NextResponse("Internal Server Error", { status: 500 })
  }
}
