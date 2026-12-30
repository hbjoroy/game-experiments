shader_type sky;

// A photographed sky without its sun (sqrt of light over `top`, north at the left edge, east a
// quarter in), and the sun's own disc and glare in front of it.
uniform sampler2D picture : filter_linear, repeat_enable;
uniform float top = 1.0;
uniform vec3 beam = vec3(8.0);
uniform vec3 towards_sun = vec3(0.0, 1.0, 0.0);

void sky() {
	vec2 uv = vec2(atan(EYEDIR.x, -EYEDIR.z) / TAU, acos(clamp(EYEDIR.y, -1.0, 1.0)) / PI);
	// The seam of atan must not pick the smallest mipmap.
	vec3 c = textureLod(picture, uv, 0.0).rgb;
	// A grain of noise hides the steps of the 8-bit picture.
	c += (fract(sin(dot(FRAGCOORD.xy, vec2(12.9898, 78.233))) * 43758.5453) - 0.5) / 255.0;
	c = c * c * top;
	// Below the horizon: haze over the sea, so that reflections of the underside are not black.
	c = mix(c, c * vec3(0.55, 0.62, 0.70), smoothstep(0.0, -0.06, EYEDIR.y));
	if (!AT_CUBEMAP_PASS) {
		float away = acos(clamp(dot(EYEDIR, towards_sun), -1.0, 1.0));
		float disc = 1.0 - smoothstep(0.0044, 0.0056, away);
		c += beam * (disc * 60.0 + 0.10 * exp(-away * 26.0) + 0.012 * exp(-away * 5.0));
	}
	COLOR = c;
}
