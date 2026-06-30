import { connectToDatabase, placeRepository } from '../lib/server-database'

const samplePlaces = [
  {
    source_video_id: "sample_video_1",
    source_video_title: "Korea Travel Guide",
    source_video_description: "Amazing places to visit in Korea",
    source_channel_title: "Travel Korea",
    analysis_timestamp: new Date(),
    is_korea: true,
    is_relevant: true,
    is_liked: false,
    category: "Cafe",
    food_type: "Specialty pastries, desserts, and coffee",
    main_subject: "Cafe hopping in Seoul's Ikseondong area",
    detailed_description: "Explore the charming and trendy cafes of Seoul, especially in the Ikseondong area. You'll find a delightful mix of traditional and modern aesthetics, offering unique and visually stunning pastries, desserts, and drinks. From rainbow croissants to elaborate strawberry toast, the options are endless and perfect for a sweet break.",
    actions: ["eating", "drinking coffee", "exploring", "taking photos"],
    setting: "A mix of modern and traditional-style cafes, some with outdoor seating and unique decor, set within narrow alleyways.",
    key_objects: ["pastries", "croissants", "strawberry toast", "iced coffee", "traditional Korean architecture"],
    mood: "Trendy",
    group_size: 2,
    location_type: "Neighborhood",
    location: "Seoul, Jongno-gu, Ikseon-dong",
    transcript: "One, go cafe hopping, especially in the Ikseondong area. There are so many unique and aesthetic cafes all over Seoul, you'll be overwhelmed by choices.",
    transcript_en: "One, go cafe hopping, especially in the Ikseondong area. There are so many unique and aesthetic cafes all over Seoul, you'll be overwhelmed by choices.",
    ocr_text: "1. Go cafe hopping\n1. CAFE HOPPING\nespecially in the\nIkseondong area\nthere are so\naesthetic cafes\nall over Seoul\nyou'll be overwhelmed\nby choices",
    relevant_caption: true,
    estimated_cost: "$$",
    recommended_time: "Daytime",
    accessibility: "The alleyways can be narrow and crowded, and many cafes are in renovated traditional houses which may have steps and not be fully accessible.",
    local_insights: "The Ikseondong area is particularly recommended for its high concentration of unique and aesthetic cafes hidden in a maze of alleyways.",
    grounded_knowledge: "Ikseon-dong is a neighborhood in Seoul known for its maze of narrow alleyways filled with renovated hanok (traditional Korean houses) that have been converted into cafes, restaurants, and shops. It blends historical architecture with modern trends.",
    google_maps_link: "https://www.google.com/maps/place/Ikseon-dong,+Jongno-gu,+Seoul,+South+Korea/",
    website: "N/A",
  },
  {
    source_video_id: "sample_video_2",
    source_video_title: "Korea Travel Guide",
    source_video_description: "Amazing places to visit in Korea",
    source_channel_title: "Travel Korea",
    analysis_timestamp: new Date(),
    is_korea: true,
    is_relevant: true,
    is_liked: false,
    category: "Nature",
    food_type: "N/A",
    main_subject: "Watching the sunset from N Seoul Tower on Namsan Mountain",
    detailed_description: "Take a scenic cable car ride up Namsan Mountain to reach the iconic N Seoul Tower. From the top, you can witness a breathtaking panoramic sunset over the sprawling cityscape of Seoul. It's a romantic and unforgettable experience, offering stunning views and photo opportunities.",
    actions: ["riding a cable car", "watching the sunset", "sightseeing", "placing a love lock"],
    setting: "An observation tower on a mountain overlooking a major city at sunset.",
    key_objects: ["N Seoul Tower", "cable car", "love locks", "city skyline"],
    mood: "Romantic",
    group_size: 2,
    location_type: "Landmark",
    location: "105 Namsangongwon-gil, Yongsan-gu, Seoul, South Korea",
    transcript: "Two, catch a cable car up Namsan Mountain to witness the most breathtaking sunset over the city from N Seoul Tower.",
    transcript_en: "Two, catch a cable car up Namsan Mountain to witness the most breathtaking sunset over the city from N Seoul Tower.",
    ocr_text: "2. Catch a cable car\n2. N SEOUL TOWER SUNSET\nup Namsan Mountain\nmost breathtaking\nsunset over\nthe city from\nN Seoul Tower",
    relevant_caption: true,
    estimated_cost: "$$",
    recommended_time: "Evening",
    accessibility: "The cable car and tower have elevators, but getting to the cable car station may involve slopes.",
    local_insights: "The tower base is famous for its 'love locks,' where couples attach padlocks to the fences as a symbol of their love.",
    grounded_knowledge: "N Seoul Tower, officially the YTN Seoul Tower, is a communication and observation tower on Namsan Mountain in central Seoul. At 236 meters, it marks the second-highest point in Seoul and is a major tourist landmark.",
    google_maps_link: "https://www.google.com/maps/place/N+Seoul+Tower/data=!4m2!3m1!1s0x357ca253092f2323:0x9952a31de6447266?sa=X&ved=2ahUKEwjGq66u5PqGAxU3sFYBHQ1zB-kQ8gF6BAgSEAE",
    website: "https://www.seoultower.co.kr/",
  },
  {
    source_video_id: "sample_video_3",
    source_video_title: "Korea Travel Guide",
    source_video_description: "Amazing places to visit in Korea",
    source_channel_title: "Travel Korea",
    analysis_timestamp: new Date(),
    is_korea: true,
    is_relevant: true,
    is_liked: false,
    category: "Cultural Experience",
    food_type: "N/A",
    main_subject: "Renting and wearing a traditional Hanbok",
    detailed_description: "Immerse yourself in Korean history by dressing like royalty. Rent a beautiful, traditional Hanbok from one of the many shops near the palaces. You can choose from a wide variety of colors and styles to feel like a prince or princess for a day while exploring historical sites.",
    actions: ["renting clothes", "dressing up", "taking photos", "exploring"],
    setting: "A rental shop filled with colorful traditional garments, and then historical palace grounds.",
    key_objects: ["Hanbok (traditional Korean dress)", "rental shop", "palace"],
    mood: "Elegant",
    group_size: -1,
    location_type: "Shop",
    location: "Various rental shops near Gyeongbokgung Palace, Seoul",
    transcript: "Three, dress like royalty in a traditional hanbok. I felt like such a princess.",
    transcript_en: "Three, dress like royalty in a traditional hanbok. I felt like such a princess.",
    ocr_text: "3. Dress like\n3. RENT A HANBOK\ntraditional hanbok\nI felt like\nsuch a princess",
    relevant_caption: true,
    estimated_cost: "$$",
    recommended_time: "Daytime",
    accessibility: "N/A",
    local_insights: "Wearing a Hanbok often grants you free entry into the royal palaces like Gyeongbokgung.",
    grounded_knowledge: "Hanbok is the traditional clothing of the Korean people. It is characterized by vibrant colors and simple lines without pockets. While it was worn daily until about a century ago, it is now primarily worn on special occasions and holidays, or by tourists for cultural experiences.",
    google_maps_link: "N/A",
    website: "N/A",
  }
]

async function seedDatabase() {
  try {
    console.log('🌱 Starting database seeding...')
    
    await connectToDatabase()
    
    // Check if data already exists
    const existingPlaces = await placeRepository.findAll()
    if (existingPlaces.length > 0) {
      console.log(`📊 Database already contains ${existingPlaces.length} places. Skipping seeding.`)
      return
    }
    
    // Insert sample data
    const createdPlaces = await placeRepository.createMany(samplePlaces)
    console.log(`✅ Successfully seeded ${createdPlaces.length} places to the database`)
    
  } catch (error) {
    console.error('❌ Error seeding database:', error)
  }
}

// Run seeding if this file is executed directly
if (require.main === module) {
  seedDatabase().then(() => {
    console.log('🎉 Database seeding completed!')
    process.exit(0)
  }).catch((error) => {
    console.error('💥 Database seeding failed:', error)
    process.exit(1)
  })
}

export { seedDatabase }
