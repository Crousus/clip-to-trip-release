#!/bin/bash

# MongoDB initialization script for travel-buddy database
# This script creates the initial database and collections

echo "Creating travel_buddy database and collections..."

# Switch to travel_buddy database
mongo travel_buddy --eval "
  // Create collections
  db.createCollection('locations');
  db.createCollection('videos');
  db.createCollection('users');
  db.createCollection('bookmarks');
  
  // Create indexes for better performance
  db.locations.createIndex({ 'coordinates': '2dsphere' });
  db.locations.createIndex({ 'name': 1 });
  db.locations.createIndex({ 'country': 1 });
  
  db.videos.createIndex({ 'location_id': 1 });
  db.videos.createIndex({ 'upload_date': -1 });
  db.videos.createIndex({ 'tags': 1 });
  
  db.users.createIndex({ 'email': 1 }, { unique: true });
  db.users.createIndex({ 'username': 1 }, { unique: true });
  
  db.bookmarks.createIndex({ 'user_id': 1 });
  db.bookmarks.createIndex({ 'location_id': 1 });
  db.bookmarks.createIndex({ 'created_at': -1 });
  
  print('Database and collections created successfully!');
"
