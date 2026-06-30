import mongoose from 'mongoose'

export interface DatabaseConfig {
  host: string
  port: string
  username: string
  password: string
  database: string
}

export function getDatabaseConfig(): DatabaseConfig {
  return {
    host: process.env.MONGO_HOST || 'localhost',
    port: process.env.MONGO_PORT || '27017',
    username: process.env.MONGO_USERNAME || 'admin',
    password: process.env.MONGO_PASSWORD || 'password123',
    database: process.env.MONGO_DATABASE || 'travel_buddy'
  }
}

export function getConnectionString(): string {
  const config = getDatabaseConfig()
  
  if (config.username && config.password) {
    return `mongodb://${config.username}:${config.password}@${config.host}:${config.port}/${config.database}`
  } else {
    return `mongodb://${config.host}:${config.port}/${config.database}`
  }
}

let cachedConnection: typeof mongoose | null = null

export async function connectToDatabase() {
  if (cachedConnection) {
    return cachedConnection
  }

  try {
    const connectionString = process.env.MONGODB_URI || getConnectionString()
    
    const connection = await mongoose.connect(connectionString, {
      bufferCommands: false,
    })

    cachedConnection = connection
    console.log('✅ Connected to MongoDB')
    return connection
  } catch (error) {
    console.error('❌ Error connecting to MongoDB:', error)
    throw error
  }
}

export async function disconnectFromDatabase() {
  if (cachedConnection) {
    await mongoose.disconnect()
    cachedConnection = null
    console.log('📤 Disconnected from MongoDB')
  }
}
