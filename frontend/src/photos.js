// Real places, photographed by Wikimedia Commons contributors. The files are
// in public/photos. The licences require these credits to stay on the site.
const COMMONS = "https://commons.wikimedia.org/wiki/File:"
const BY_SA_4 = { license: "CC BY-SA 4.0", licenseUrl: "https://creativecommons.org/licenses/by-sa/4.0/" }
const BY_SA_3 = { license: "CC BY-SA 3.0", licenseUrl: "https://creativecommons.org/licenses/by-sa/3.0/" }
const FREE_ART = { license: "Free Art License", licenseUrl: "https://artlibre.org/licence/lal/en/" }

export const PHOTOS = {
  hero: {
    alt: "The City Palace in Udaipur glowing in evening light above Lake Pichola",
    title: "City Palace, Udaipur",
    author: "Jakub Hałun",
    page: `${COMMONS}20191207_City_Palace,_Udaipur_1701_7325.jpg`,
    ...BY_SA_4,
  },
  goa: {
    alt: "Coconut palms along the edge of a sandy beach in Goa",
    title: "Beach trees",
    author: "Ramakanth15",
    page: `${COMMONS}Beach_tress.jpg`,
    ...BY_SA_4,
  },
  "goa-guide": {
    alt: "Large rounded rocks at the water's edge on Palolem Beach",
    title: "Rocks on Palolem Beach",
    author: "Vachary",
    page: `${COMMONS}Rocks_on_Palolem_Beach_South_Goa.jpg`,
    ...BY_SA_4,
  },
  udaipur: {
    alt: "Old houses and steps along the shore of Lake Pichola in Udaipur",
    title: "Lake Pichola, City Palace, Udaipur",
    author: "Jakub Hałun",
    page: `${COMMONS}20191207_Lake_Pichola,_City_Palace,_Udaipur,_1516_7254.jpg`,
    ...BY_SA_4,
  },
  "udaipur-guide": {
    alt: "Udaipur's old city seen across Lake Pichola at dusk",
    title: "Lake Pichola, Udaipur",
    author: "Jakub Hałun",
    page: `${COMMONS}20191207_Lake_Pichola,_Udaipur,_1652_7315.jpg`,
    ...BY_SA_4,
  },
  munnar: {
    alt: "Rows of tea bushes under misty hills in Munnar",
    title: "Munnar tea garden",
    author: "Joydeep Chakraborty",
    page: `${COMMONS}Munnar_tea_garden_Nov-2026.jpg`,
    ...BY_SA_4,
  },
  "munnar-guide": {
    alt: "A tall tree among tea gardens, with mountains fading into cloud",
    title: "Munnar tea garden 4",
    author: "Joydeep Chakraborty",
    page: `${COMMONS}Munnar_tea_garden_Nov-2026_4.jpg`,
    ...BY_SA_4,
  },
  mumbai: {
    alt: "A wooden passenger ferry on Mumbai harbour with gulls overhead",
    title: "Ferry near Gateway of India",
    author: "A.Savin",
    page: `${COMMONS}Thane_Creek_and_Elephanta_Island_03-2016_-_img36_ferry_near_Gateway_of_India.jpg`,
    ...FREE_ART,
  },
  "mumbai-guide": {
    alt: "The Gateway of India arch in Mumbai with a crowd at its base",
    title: "Gateway Of India",
    author: "Joe Ravi",
    page: `${COMMONS}Gateway_Of_India.jpg`,
    ...BY_SA_3,
  },
}
