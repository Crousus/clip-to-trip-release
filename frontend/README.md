# Frontend

The Clip-to-Trip web interface. It presents the geocoded places the pipeline
produced and links each one back to the video it came from, so discovery and
planning stay in the same place. The student in the thesis scenario uses this
interface to turn a pile of saved videos into a mapped shortlist.

It is a Next.js application that reads directly from MongoDB and Pinecone through
its own API routes. There is no separate backend service.

## Stack

- Next.js 15, React 19, and TypeScript
- Tailwind CSS for styling and Radix UI for components
- Leaflet with React Leaflet for the map, over OpenStreetMap tiles
- MongoDB through Mongoose for place data
- Pinecone for semantic search

## What the interface does

- **Map view.** Places appear as category-coloured markers. A viewport filter
  restricts the result set to the area currently on screen, and nearby markers
  cluster so dense areas stay legible.
- **Inspire Feed.** A full-screen vertical video feed (`app/inspire/`). Each video
  shows the place records extracted from it next to the player, which keeps the
  creator's context beside the structured data.
- **Search.** Two modes: a MongoDB text search and a semantic search backed by
  Pinecone, so a query such as "cosy neighbourhood cafes" works without exact
  keywords.
- **Filters and saving.** Category and cost filters, and a save action that keeps a
  shortlist without leaving the map or video context.

## Project structure

```
app/            Next.js routes, including app/api/* (data access) and app/inspire/
components/     React components
lib/            database.ts (Mongo connection), models.ts (Mongoose schemas),
                repositories.ts (data access), types.ts, data.ts (fetching)
store/          client-side state
scripts/        database seeding and maintenance
styles/         global styles
public/         static assets
```

Data flows from the `lib/` repositories through the `app/api/*` routes to the
components. To add a field, define it in `lib/types.ts`, extend the Mongoose model
in `lib/models.ts`, add a repository method in `lib/repositories.ts`, and surface it
through `lib/data.ts`.

## Running it

```bash
npm install
npm run dev
```

The app reads a `.env.local` file, which is not in this repository. It expects:

- the MongoDB settings (`MONGODB_URI`, or the separate `MONGO_*` parts),
- the Pinecone settings (`PINECONE_API_KEY`, `PINECONE_INDEX`, and an optional
  `PINECONE_NAMESPACE`),
- the per-region settings (`COUNTRIES`, `COLLECTIONS`, `PINECONE_NAMESPACES`, and
  `DEFAULT_COUNTRY`), which map each region to its MongoDB collection and Pinecone
  namespace.

The same MongoDB instance and Pinecone index the pipeline writes to are the ones
this app reads from.
