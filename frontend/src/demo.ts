export type Direction = 'studio' | 'fieldnotes' | 'courseroom';
export type MomentId = 'climb' | 'descent' | 'rhythm';
export type Drawer = 'course' | 'rider' | 'details' | null;
export type BikeType = 'Road' | 'TT / Tri' | 'Gravel';

export interface Rider {
  cp: number;
  wPrime: number;
  weight: number;
  bike: BikeType;
}

export interface Course {
  id: string;
  name: string;
  location: string;
  description: string;
  distance: number;
  ascent: number;
  constantSeconds: number;
  variableSeconds: number;
}

export interface Moment {
  id: MomentId;
  number: number;
  name: string;
  action: string;
  instruction: string;
  why: string;
  power: number;
  start: number;
  end: number;
  grade: number;
  color: string;
  mapX: number;
  mapY: number;
}

export interface DemoPlan {
  course: Course;
  rider: Rider;
  moments: Moment[];
}

export const DIRECTIONS: { id: Direction; number: string; name: string; description: string }[] = [
  { id: 'studio', number: '01', name: 'Route Studio', description: 'The balanced workspace' },
  { id: 'fieldnotes', number: '02', name: 'Field Notes', description: 'The personal race briefing' },
  { id: 'courseroom', number: '03', name: 'Course Room', description: 'The immersive map experience' },
];

export const COURSES: Course[] = [
  {
    id: 'ridgeway',
    name: 'Ridgeway Loop',
    location: 'Rolling countryside',
    description: 'A ridge climb, a sweeping descent, and a long valley return. Built to show the pacing story.',
    distance: 42,
    ascent: 680,
    constantSeconds: 4200,
    variableSeconds: 4122,
  },
  {
    id: 'coast',
    name: 'Coast Road TT',
    location: 'Open coastal roads',
    description: 'A shorter out-and-back with a rise above the coast. A different demo course, not a real route.',
    distance: 20,
    ascent: 180,
    constantSeconds: 1905,
    variableSeconds: 1884,
  },
  {
    id: 'summit',
    name: 'Alpine Passage',
    location: 'Mountain roads',
    description: 'A climbing-focused illustration with a descent and a gentler approach. Fictional geometry.',
    distance: 28,
    ascent: 1120,
    constantSeconds: 4820,
    variableSeconds: 4705,
  },
];

export const INITIAL_RIDER: Rider = { cp: 280, wPrime: 20, weight: 75, bike: 'Road' };

export function isDirection(value: string): value is Direction {
  return DIRECTIONS.some(direction => direction.id === value);
}

export function createDemoPlan(course: Course, rider: Rider): DemoPlan {
  // Scaling these synthetic fixtures illustrates editing, not a physics model.
  const scale = rider.cp / INITIAL_RIDER.cp;
  return {
    course,
    rider: { ...rider },
    moments: [
      {
        id: 'climb', number: 1, name: 'The ridge climb', action: 'Make the climb count.',
        instruction: 'Give a little more where the road asks more.',
        why: 'Use some of your limited energy reserve on this rise, then ease over the crest.',
        power: Math.round(345 * scale), start: course.distance * 0.19,
        end: course.distance * 0.25, grade: 6.8, color: '#b95d3b',
        mapX: 518, mapY: 165,
      },
      {
        id: 'descent', number: 2, name: 'The long descent', action: 'Let the road do the work.',
        instruction: 'Ease off. Keep something for the next climb.',
        why: 'Below CP, the real model would evaluate energy recovery. This preview illustrates that riding cue.',
        power: Math.round(190 * scale), start: course.distance * 0.32,
        end: course.distance * 0.43, grade: -4.2, color: '#477c8d',
        mapX: 555, mapY: 315,
      },
      {
        id: 'rhythm', number: 3, name: 'The valley return', action: 'Find your finishing rhythm.',
        instruction: 'Stay smooth through the valley. Avoid the surges.',
        why: 'A controlled, repeatable effort keeps the plan simple when the terrain settles.',
        power: Math.round(250 * scale), start: course.distance * 0.55,
        end: course.distance * 0.72, grade: 0.6, color: '#5e7d52',
        mapX: 337, mapY: 379,
      },
    ],
  };
}

export function formatTime(totalSeconds: number): string {
  const rounded = Math.round(totalSeconds);
  const hours = Math.floor(rounded / 3600);
  const minutes = Math.floor((rounded % 3600) / 60);
  const seconds = rounded % 60;
  return hours
    ? `${hours}:${String(minutes).padStart(2, '0')}:${String(seconds).padStart(2, '0')}`
    : `${minutes}:${String(seconds).padStart(2, '0')}`;
}

export function setupMatches(plan: DemoPlan, course: Course, rider: Rider): boolean {
  return plan.course.id === course.id
    && (Object.keys(rider) as (keyof Rider)[]).every(key => rider[key] === plan.rider[key]);
}

export function demoCsv(plan: DemoPlan, stale: boolean): string {
  const header = 'data_kind,input_status,course,section,start_km,end_km,target_power_w,critical_power_w';
  return [
    header,
    ...plan.moments.map(moment => [
      'synthetic_design_fixture', stale ? 'stale' : 'current', plan.course.name,
      moment.name, moment.start.toFixed(2), moment.end.toFixed(2),
      moment.power, plan.rider.cp,
    ].join(',')),
  ].join('\n') + '\n';
}

export const ELEVATION_SHAPE = [
  0.08, 0.10, 0.14, 0.25, 0.44, 0.75, 0.9, 0.94,
  0.63, 0.32, 0.18, 0.16, 0.20, 0.28, 0.46, 0.70,
  0.64, 0.38, 0.23, 0.16, 0.12, 0.14, 0.18, 0.14, 0.1,
];

export const POWER_SHAPE = [
  { fraction: 0, power: 250 }, { fraction: 0.10, power: 310 },
  { fraction: 0.19, power: 345 }, { fraction: 0.25, power: 190 },
  { fraction: 0.43, power: 250 }, { fraction: 0.49, power: 310 },
  { fraction: 0.55, power: 250 }, { fraction: 0.73, power: 310 },
  { fraction: 0.81, power: 250 }, { fraction: 0.9, power: 190 },
  { fraction: 1, power: 190 },
];
