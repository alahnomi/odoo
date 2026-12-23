/** @odoo-module **/
import { loadJS } from "@web/core/assets";

const WORLD_JSON_URL = "/cyllo_analytics/static/src/assets/world.json";
// d3_geo needs the d3 global that d3_array creates, so they load in this order.
const D3_SCRIPTS = [
    "/cyllo_analytics/static/lib/map/d3_array.min.js",
    "/cyllo_analytics/static/lib/map/d3_geo.min.js",
];

let worldMapReady = null;

/**
 * Download the world GeoJSON (about 5.5 MB), load d3 and register the "World"
 * map with ECharts - once per page. Every map chart shares the same promise;
 * it is dropped on failure so that the next render can retry.
 *
 * @returns {Promise<void>}
 */
function loadWorldMap() {
    if (!worldMapReady) {
        worldMapReady = (async () => {
            const worldRequest = fetch(WORLD_JSON_URL).then((response) => {
                if (!response.ok) {
                    throw new Error(`Could not load ${WORLD_JSON_URL}: ${response.status}`);
                }
                return response.json();
            });
            const scriptsRequest = (async () => {
                for (const url of D3_SCRIPTS) {
                    await loadJS(url);
                }
            })();
            const [worldJson] = await Promise.all([worldRequest, scriptsRequest]);
            echarts.registerMap('World', worldJson);
        })().catch((error) => {
            worldMapReady = null;
            throw error;
        });
    }
    return worldMapReady;
}

/**
 * Floor the number to the nearest value of to.
 *
 * @param {number} number - The number to floor.
 * @param {number} to - The value to which the number will be floored.
 * @returns {number} The floored number.
 */
function floorTo(number, to){
    return Math.floor(number / to) * to
}

/**
 * Ceil the number to the nearest value of to.
 *
 * @param {number} number - The number to ceil.
 * @param {number} to - The value to which the number will be ceiled.
 * @returns {number} The ceiled number.
 */
function ceilTo(number, to){
    return Math.ceil(number / to) * to
}

/**
 * This function creates a world map chart using the ECharts library.
 *
 * @param {Object} env - An object containing variables such as the dimension, measures, and data.
 * @param {Object} values - An object containing values for the chart such as the tooltip, visualMap, and series.
 * @returns {Object} The values object with the chart settings.
 */
export async function worldMapChart(env, values) {
    const valueTotalList = env.data.map(item => item[env.measures[0]]).sort((a, b) => a - b)
    await loadWorldMap();
    const projection = d3.geoEquirectangular();
    values.tooltip = {
        trigger: "item",
        showDelay: 0,
        transitionDuration: 0.2
    }
    let max = valueTotalList.length ? ceilTo(valueTotalList[valueTotalList.length-1], 1000) : 15000
    let min = valueTotalList.length ? floorTo(valueTotalList[0], 1000) : 1000
    let color = ['#313695', '#4575b4', '#74add1', '#abd9e9', '#e0f3f8', '#ffffbf',
                '#fee090', '#fdae61', '#f46d43', '#d73027', '#a50026']
    if (env.params.themeColor) {
        color = env.params.themeColor
    }
    values.visualMap = {
        right: 10,
        min,
        max,
        inRange: {
            color
        },
        text: ['High', 'Low'],
        calculable: true
    }
    values.series = [{
        ...values.series[0],
        map: 'World',
        projection: {
            project: function(point) {
                return projection(point);
            },
            unproject: function(point) {
                return projection.invert(point);
            }
        },
        data: env.data.map(item => {
            return {
                name: item[env.dimension],
                value: item[env.measures[0]]
            }
        }).filter(item => item.name)
    }]
    delete values.xAxis
    delete values.yAxis
    delete values.legend
    return values
}