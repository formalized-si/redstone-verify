// Two-digit hex seven-segment decoder: the byte x = {x7, ..., x0} shown as two hex digits.
// Low digit {x3, x2, x1, x0} -> segments a0..g0 (right digit), high digit {x7, x6, x5, x4} -> a1..g1 (left digit).
// Segments: a top, b upper right, c lower right, d bottom, e lower left, f upper left, g middle; 1 = lit.
// Glyphs 0 1 2 3 4 5 6 7 8 9 A b C d E F (6 with its top bar, 7 = a b c, 9 with its bottom bar).
module sevenseg2(input x0, input x1, input x2, input x3, input x4, input x5, input x6, input x7,
                 output a0, output b0, output c0, output d0, output e0, output f0, output g0,
                 output a1, output b1, output c1, output d1, output e1, output f1, output g1);
  wire [3:0] lo = {x3, x2, x1, x0};
  wire [3:0] hi = {x7, x6, x5, x4};
  // {a, b, c, d, e, f, g}
  assign {a0, b0, c0, d0, e0, f0, g0} =
    lo == 4'h0 ? 7'b1111110 :  // 0
    lo == 4'h1 ? 7'b0110000 :  // 1
    lo == 4'h2 ? 7'b1101101 :  // 2
    lo == 4'h3 ? 7'b1111001 :  // 3
    lo == 4'h4 ? 7'b0110011 :  // 4
    lo == 4'h5 ? 7'b1011011 :  // 5
    lo == 4'h6 ? 7'b1011111 :  // 6
    lo == 4'h7 ? 7'b1110000 :  // 7
    lo == 4'h8 ? 7'b1111111 :  // 8
    lo == 4'h9 ? 7'b1111011 :  // 9
    lo == 4'hA ? 7'b1110111 :  // A
    lo == 4'hB ? 7'b0011111 :  // b
    lo == 4'hC ? 7'b1001110 :  // C
    lo == 4'hD ? 7'b0111101 :  // d
    lo == 4'hE ? 7'b1001111 :  // E
                7'b1000111;   // F
  assign {a1, b1, c1, d1, e1, f1, g1} =
    hi == 4'h0 ? 7'b1111110 :  // 0
    hi == 4'h1 ? 7'b0110000 :  // 1
    hi == 4'h2 ? 7'b1101101 :  // 2
    hi == 4'h3 ? 7'b1111001 :  // 3
    hi == 4'h4 ? 7'b0110011 :  // 4
    hi == 4'h5 ? 7'b1011011 :  // 5
    hi == 4'h6 ? 7'b1011111 :  // 6
    hi == 4'h7 ? 7'b1110000 :  // 7
    hi == 4'h8 ? 7'b1111111 :  // 8
    hi == 4'h9 ? 7'b1111011 :  // 9
    hi == 4'hA ? 7'b1110111 :  // A
    hi == 4'hB ? 7'b0011111 :  // b
    hi == 4'hC ? 7'b1001110 :  // C
    hi == 4'hD ? 7'b0111101 :  // d
    hi == 4'hE ? 7'b1001111 :  // E
                7'b1000111;   // F
endmodule
