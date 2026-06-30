import { NextResponse } from "next/server"
import { GetObjectCommand, HeadObjectCommand } from "@aws-sdk/client-s3"
import { Readable } from "stream"
import { s3, bucketName } from "@/lib/s3"
import { getVideoStoragePrefixForCountry } from "@/lib/server-country"

const corsHeaders = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "GET, HEAD, OPTIONS",
  "Access-Control-Allow-Headers": "Range",
  "Access-Control-Expose-Headers": "Content-Range, Content-Length, Accept-Ranges",
}

export async function OPTIONS() {
  return new NextResponse(null, {
    status: 200,
    headers: { ...corsHeaders, "Access-Control-Max-Age": "86400" },
  })
}

async function findVideoKey(videoPath: string): Promise<string | null> {
  const candidates = [
    `video_original/${videoPath}`,
    `processed_videos_new/${videoPath}`,
  ]
  for (const key of candidates) {
    try {
      await s3.send(new HeadObjectCommand({ Bucket: bucketName, Key: key }))
      return key
    } catch (err: any) {
      const status = err?.$metadata?.httpStatusCode
      if (err?.name === "NotFound" || status === 404) continue
      throw err
    }
  }
  return null
}

export async function GET(
  request: Request,
  context: { params: Promise<{ path: string[] }> }
) {
  const { path } = await context.params

  if (!path || path.length < 2) {
    return new NextResponse("Bad Request", { status: 400 })
  }

  const [country, ...rest] = path
  const storagePrefix = await getVideoStoragePrefixForCountry(country)
  const videoPath = [storagePrefix, ...rest].join("/")

  try {
    const key = await findVideoKey(videoPath)
    if (!key) {
      console.warn(
        `Video not found in either video_original or processed_videos_new: ${videoPath}`
      )
      return new NextResponse("Not Found", { status: 404 })
    }

    if (key.startsWith("processed_videos_new/")) {
      console.log(`Serving video from fallback location: ${key}`)
    }

    const rangeHeader = request.headers.get("range")
    const contentType = key.endsWith(".webm") ? "video/webm" : "video/mp4"

    const result = await s3.send(
      new GetObjectCommand({
        Bucket: bucketName,
        Key: key,
        ...(rangeHeader ? { Range: rangeHeader } : {}),
      })
    )

    const body = result.Body as Readable
    const webStream = Readable.toWeb(body) as unknown as ReadableStream

    if (rangeHeader && result.ContentRange) {
      return new NextResponse(webStream, {
        status: 206,
        headers: {
          "Content-Range": result.ContentRange,
          "Accept-Ranges": "bytes",
          "Content-Length": String(result.ContentLength ?? ""),
          "Content-Type": contentType,
          "Cache-Control": "public, max-age=31536000, immutable",
          ...corsHeaders,
        },
      })
    }

    return new NextResponse(webStream, {
      headers: {
        "Content-Length": String(result.ContentLength ?? ""),
        "Content-Type": contentType,
        "Accept-Ranges": "bytes",
        "Cache-Control": "public, max-age=31536000, immutable",
        ...corsHeaders,
      },
    })
  } catch (error: any) {
    const status = error?.$metadata?.httpStatusCode
    if (status === 416) {
      return new NextResponse("Range Not Satisfiable", { status: 416 })
    }
    console.error("Failed to serve video from S3:", error)
    return new NextResponse("Internal Server Error", { status: 500 })
  }
}
