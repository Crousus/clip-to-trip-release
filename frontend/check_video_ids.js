
const fetch = require('node-fetch');

async function checkVideoIds() {
    try {
        const response = await fetch('http://localhost:3000/api/recommendations/minimal?country=korea');
        const data = await response.json();

        console.log(`Total items: ${data.length}`);

        const videoIds = new Set();
        const emptyIds = [];

        data.forEach(item => {
            if (item.source_video_id) {
                videoIds.add(item.source_video_id);
            } else {
                emptyIds.push(item._id);
            }
        });

        console.log(`Unique video IDs: ${videoIds.size}`);
        console.log(`Items with empty video ID: ${emptyIds.length}`);

        if (videoIds.size > 0) {
            console.log('Sample video IDs:', Array.from(videoIds).slice(0, 5));
        }
    } catch (error) {
        console.error('Error:', error);
    }
}

checkVideoIds();
