module mul5(input a0, input a1, input a2, input a3, input a4, input b0, input b1, input b2, input b3, input b4, output p0, output p1, output p2, output p3, output p4, output p5, output p6, output p7, output p8, output p9);
  assign {p9, p8, p7, p6, p5, p4, p3, p2, p1, p0} = {a4, a3, a2, a1, a0} * {b4, b3, b2, b1, b0};
endmodule
