# MongoDB Setup for Travel Buddy

This directory contains the MongoDB Docker setup with a web-based management interface.

## Services Included

- **MongoDB 7.0**: The main database server
- **MongoDB Express**: Web-based MongoDB management interface

## Quick Start

1. **Configure the environment:**
   - In the repository root, copy `config.env.example` to `config.env`.
   - Fill in the values for the MongoDB and Mongo Express sections. The `docker-compose.yml` in this directory is configured to use these variables.

2. **Start the services:**
   ```bash
   cd mongodb-setup
   docker-compose up -d
   ```

3. **Access MongoDB Express:**
   - URL: `http://localhost:${MONGO_EXPRESS_PORT}` (default: `http://localhost:8081`)
   - Username: `${MONGO_EXPRESS_USERNAME}`
   - Password: `${MONGO_EXPRESS_PASSWORD}`

4. **Connect to MongoDB:**
   - Host: `localhost`
   - Port: `${MONGO_PORT}` (default: `27017`)
   - Username: `${MONGO_USERNAME}`
   - Password: `${MONGO_PASSWORD}`
   - Database: `${MONGO_DATABASE}`

## Configuration

All configuration is now managed in the central `config.env` file in the project root. The `docker-compose.yml` file reads this file to configure the services.

Refer to `config.env.example` for the full list of variables.

## Connection Examples

Update the connection strings with the values from your `config.env` file.

### Python (pymongo)
```python
from pymongo import MongoClient

# Example: mongodb://admin:password123@localhost:27017/
client = MongoClient('mongodb://${MONGO_USERNAME}:${MONGO_PASSWORD}@localhost:${MONGO_PORT}/')
db = client.${MONGO_DATABASE}
```

### Node.js (mongoose)
```javascript
const mongoose = require('mongoose');

// Example: mongoose.connect('mongodb://admin:password123@localhost:27017/travel_buddy');
mongoose.connect('mongodb://${MONGO_USERNAME}:${MONGO_PASSWORD}@localhost:${MONGO_PORT}/${MONGO_DATABASE}');
```

### MongoDB Shell
```bash
# Example: mongosh "mongodb://admin:password123@localhost:27017/travel_buddy"
mongosh "mongodb://${MONGO_USERNAME}:${MONGO_PASSWORD}@localhost:${MONGO_PORT}/${MONGO_DATABASE}"
```

## Management Commands

### Start services
```bash
docker-compose up -d
```

### Stop services
```bash
docker-compose down
```

### View logs
```bash
docker-compose logs -f
```

### Restart services
```bash
docker-compose restart
```

### Remove everything (including data)
```bash
docker-compose down -v
```

## Data Persistence

MongoDB data is persisted in a Docker volume named `mongodb_data`. This ensures your data survives container restarts and updates.

## Security Notes

⚠️ **Important**: The default credentials are for development only. For production:

1. Change all passwords in `docker-compose.yml`
2. Use environment variables for sensitive data
3. Enable MongoDB authentication
4. Use SSL/TLS connections
5. Restrict network access

## Troubleshooting

### Port conflicts
If ports 27017 or 8081 are already in use, modify the port mappings in `docker-compose.yml`:
```yaml
ports:
  - "27018:27017"  # Change 27017 to 27018
  - "8082:8081"    # Change 8081 to 8082
```

### Permission issues
Make sure the init script is executable:
```bash
chmod +x init-scripts/01-init-database.sh
```

### Container won't start
Check logs for errors:
```bash
docker-compose logs mongodb
docker-compose logs mongo-express
```
