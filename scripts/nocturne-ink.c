/* Browser adapter for Nocturne's stock cell stars and OKLCH color conversion. */
#include <nocturne/color.h>
#include <nocturne/twinkle.h>

static const NtRgba star_palette[] = {
    {242, 151, 77, 255}, {205, 178, 96, 255}, {101, 184, 166, 255},
    {110, 166, 200, 255}, {195, 157, 232, 255}
};
static const NtCellStars night = {
    .seed = 20261204u,
    .density = .039,
    .alpha = .39,
    .palette = star_palette,
    .palette_count = sizeof star_palette / sizeof star_palette[0],
    .twinkle = {
        .shape = NT_TWINKLE_SINE,
        .period_us = 4600000,
        .period_range_us = 3600000,
        .floor = .25,
        .peak = .92
    }
};

static uint32_t rgb(NtRgba color)
{
    return ((uint32_t)color.red << 16) | ((uint32_t)color.green << 8) | color.blue;
}

/* High byte is opacity, low three bytes are sRGB. Zero is an empty cell. */
uint32_t afterhours_star(int32_t column, int32_t row, double time_ms)
{
    NtRgba color;
    uint32_t scalar;
    double alpha;
    bool visible;
    if (nt_cell_stars_sample(&night, (NtTimeUs)(time_ms * 1000.), column, row,
                             &visible, &scalar, &color, &alpha) != NT_RESULT_OK || !visible) {
        return 0;
    }
    return ((uint32_t)(alpha * 255. + .5) << 24) | rgb(color);
}

/* Convert the chromatic ink to displayable RGB while preserving OKLCH lightness. */
uint32_t afterhours_ink(double degrees)
{
    const NtColor ink = {
        .space = NT_COLOR_OKLCH, .channel = {.794, .172, degrees, 0.}, .alpha = 1.
    };
    NtRgba color;
    return nt_color_to_rgba(ink, NT_GAMUT_REDUCE_CHROMA, &color) == NT_RESULT_OK
        ? rgb(color) : 0xe7be76;
}
