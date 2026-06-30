import { Pinecone } from '@pinecone-database/pinecone'

if (!process.env.PINECONE_API_KEY) {
  throw new Error('PINECONE_API_KEY environment variable not set')
}

const pinecone = new Pinecone({
  apiKey: process.env.PINECONE_API_KEY,
})

if (!process.env.PINECONE_INDEX) {
  throw new Error('PINECONE_INDEX environment variable not set')
}

export const pineconeIndex = pinecone.index(process.env.PINECONE_INDEX)
